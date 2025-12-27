import threading

class Node:
    def __init__(self, left=None, right=None, key="", resp=""):
        self.left = left
        self.right = right
        self.key = key
        self.resp = resp

class LRU:
    def __init__(self, cache_size):
        self.head = Node(None, None, "", "")
        self.tail = Node(None, None, "", "")
        self.head.right = self.tail
        self.tail.left = self.head
        self.map = {}
        self.max_size = cache_size
        self.lock = threading.Lock()


    def add_at_head(self, n):
        self.head.right.left = n
        n.right = self.head.right
        self.head.right = n
        n.left = self.head
        self.map[n.key] = n

    def remove_node(self, n):
        if n.key not in self.map: return
        n.left.right = n.right
        n.right.left = n.left
        n.left = None
        n.right = None
        del self.map[n.key]
        
    def evict_node_at_tail(self):
        if self.tail.left == self.head: return
        n = self.tail.left
        print("lru_evict key", n.key)
        self.remove_node(n)
    
    def look_up(self, key):
        print("lru_look_up", key)
        with self.lock:
            if key not in self.map:
                print("lru_look_up cache miss", key)
                return None
            print("lru_look_up cache hit", key)
            n = self.map[key]
            self.remove_node(n)
            self.add_at_head(n)
            return n.resp
    
    def add_to_cache(self, key, resp):
        print("lru_add_to_cache", key, resp)
        with self.lock:
            # if already present in linkedlist remove the old node and keep the new node at head 
            if key in self.map: self.remove_node(self.map[key])
            if len(self.map) == self.max_size:
                print("lru_cache full", key)
                self.evict_node_at_tail()
            self.add_at_head(Node(None, None, key, resp))
    
    def invalidate(self, key):
        print("lru_invalidate", key)
        with self.lock:
            if key in self.map: self.remove_node(self.map[key])
    
    def get_curr_size(self): return len(self.map)

