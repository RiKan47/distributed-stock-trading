import http from 'k6/http';
import { check } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

const journeys = new Counter('journeys');
const intents = new Counter('intents');
const replays = new Counter('replays');
const journeyOk = new Rate('journey_ok');
const journeyDuration = new Trend('journey_duration_ms', true);
const tradeDuration = new Trend('trade_duration_ms', true);
const lookupDuration = new Trend('lookup_duration_ms', true);
const orderDuration = new Trend('order_duration_ms', true);
const replayDuration = new Trend('replay_duration_ms', true);

const vus = Number(__ENV.VUS || 8);
const iterations = Number(__ENV.ITERATIONS || 300);
const baseUrl = __ENV.BASE_URL || 'http://127.0.0.1:6169';
const runId = __ENV.RUN_ID || 'local';

export const options = {
  scenarios: {
    trading: {
      executor: 'shared-iterations',
      vus,
      iterations,
      maxDuration: '2m',
    },
  },
  thresholds: {
    checks: ['rate==1'],
    http_req_failed: ['rate==0'],
    journey_ok: ['rate==1'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
};

const requestParams = {
  headers: { 'Content-Type': 'application/json' },
  timeout: '10s',
};

function responseJson(response) {
  try {
    return response.json();
  } catch (_) {
    return null;
  }
}

function sameTradeResult(left, right) {
  if (!left || !left.data || !right || !right.data) return false;
  const leftKeys = Object.keys(left.data).sort();
  const rightKeys = Object.keys(right.data).sort();
  if (JSON.stringify(leftKeys) !== JSON.stringify(rightKeys)) return false;
  const fields = ['transaction_number', 'request_id', 'name', 'type', 'quantity', 'new_quantity'];
  return fields.length === leftKeys.length && fields.every((field) => left.data[field] === right.data[field]);
}

export default function () {
  const started = Date.now();
  const requestId = `${runId}-${__VU}-${__ITER}`;
  const orderType = __ITER % 2 === 0 ? 'buy' : 'sell';
  const body = { name: 'GameStart', type: orderType, quantity: 1 };
  const params = {
    ...requestParams,
    headers: { ...requestParams.headers, 'Idempotency-Key': requestId },
  };

  journeys.add(1);
  intents.add(1);

  const stockResponse = http.get(`${baseUrl}/stocks/GameStart`, requestParams);
  lookupDuration.add(stockResponse.timings.duration);
  const stock = responseJson(stockResponse);
  const stockOk = check(stockResponse, {
    'stock lookup succeeds': (response) => response.status === 200 && stock && stock.data && stock.data.name === 'GameStart'
      && Number.isInteger(stock.data.quantity) && stock.data.quantity >= 0,
  });

  const tradeResponse = http.post(`${baseUrl}/orders`, JSON.stringify(body), params);
  tradeDuration.add(tradeResponse.timings.duration);
  const trade = responseJson(tradeResponse);
  const tradeOk = check(tradeResponse, {
    'trade commits with an idempotent result': (response) => response.status === 200
      && trade && trade.data && trade.data.request_id === requestId
      && Number.isInteger(trade.data.transaction_number) && trade.data.transaction_number >= 0
      && trade.data.name === body.name && trade.data.type === body.type
      && trade.data.quantity === body.quantity && Number.isInteger(trade.data.new_quantity),
  });

  let orderOk = false;
  if (trade && trade.data && Number.isInteger(trade.data.transaction_number)) {
    const orderResponse = http.get(`${baseUrl}/orders/${trade.data.transaction_number}`, requestParams);
    orderDuration.add(orderResponse.timings.duration);
    const order = responseJson(orderResponse);
    orderOk = check(orderResponse, {
      'order lookup matches the committed trade': (response) => response.status === 200
        && order && order.data
        && order.data.number === trade.data.transaction_number
        && order.data.request_id === requestId
        && order.data.name === body.name
        && order.data.type === body.type
        && order.data.quantity === body.quantity,
    });
  } else {
    check(false, { 'order lookup matches the committed trade': (passed) => passed });
  }

  let replayOk = true;
  if ((__ITER + 1) % 5 === 0) {
    replays.add(1);
    const replayResponse = http.post(`${baseUrl}/orders`, JSON.stringify(body), params);
    replayDuration.add(replayResponse.timings.duration);
    const replay = responseJson(replayResponse);
    replayOk = check(replayResponse, {
      'same-key replay returns the original result': (response) => response.status === 200
        && sameTradeResult(replay, trade),
    });
  }

  const passed = stockOk && tradeOk && orderOk && replayOk;
  journeyOk.add(passed);
  journeyDuration.add(Date.now() - started);
}

export function handleSummary(data) {
  const metrics = data.metrics || {};
  const values = (name) => (metrics[name] && metrics[name].values) || {};
  const summary = {
    counters: {
      journeys: values('journeys').count || 0,
      intents: values('intents').count || 0,
      replays: values('replays').count || 0,
    },
    checks: {
      rate: values('checks').rate ?? null,
    },
    http_req_failed: {
      rate: values('http_req_failed').rate ?? null,
    },
    journey_ok: {
      rate: values('journey_ok').rate ?? null,
    },
    journey_duration_ms: {
      avg: values('journey_duration_ms').avg ?? null,
      p90: values('journey_duration_ms')['p(90)'] ?? null,
      p95: values('journey_duration_ms')['p(95)'] ?? null,
      p99: values('journey_duration_ms')['p(99)'] ?? null,
    },
    metrics,
  };
  const serialized = JSON.stringify(summary, null, 2);
  const result = { stdout: `k6 trading: ${summary.counters.journeys} journeys, ${summary.counters.replays} replays, checks=${summary.checks.rate}, HTTP failures=${summary.http_req_failed.rate}\n` };
  if (__ENV.RESULT_FILE) {
    result[__ENV.RESULT_FILE] = `${serialized}\n`;
  }
  return result;
}
