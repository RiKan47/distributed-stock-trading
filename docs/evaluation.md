### Instructions on AWS deployment

- Installing AWS CLI, Obtaining AWS Credentials, Configuring AWS Setting from lablet5 are followed as is. Also install docker in the instance as per lab0.
#### First EC2 instance
- Ubuntu 20.04 LTS image is used. AMI Id is `ami-0aa2b7722dc1b5612`.
- An instance is started from the above image from the following command:
    - ```bash
      aws ec2 run-instances --image-id ami-0aa2b7722dc1b5612 --instance-type t2.medium --key-name vockey > instance.json
      ```
- Capture the `InstanceId` from the `instance.json` file from above.
    - InstanceId for our case: `i-054646de6f19983eb`
- Capture the instance details with desribe-instance command:
    - ```
      aws ec2 describe-instances --instance-id <instance-id> > describe_instance.json
      ```
- Capture the publicDNS and publicIP from the above describe_instance.json file.
    - Our case:
        ```bash
        "Association": {
            "IpOwnerId": "amazon",
            "PublicDnsName": "ec2-54-211-150-136.compute-1.amazonaws.com",
            "PublicIp": "54.211.150.136"
        }
        ```
#### Access EC2 instance via SSH
- As mentioned in lablet, grant permission for the PEM key. get labsuser.pem file from aws lab.
    - ```bash
      chmod 400 labsuser.pem
      ```
- Command to authorize port 22 (used by ssh) in the default security group.
    - ```bash
      aws ec2 authorize-security-group-ingress --group-name default --protocol tcp --port 22 --cidr 0.0.0.0/0
      ```
    - Same command is used to expose the port where the application is hosted. (5001 for this lab)
    - ignore if it says `already exists`
- Connect to instance via SSH:
```bash
ssh -i labsuser.pem ubuntu@<instances-public-DNS-name>
```

#### Pull Lab code

Move the lab src code to the AWS instance created now. 

Code can be moved to the instance using scp (zip the full lab project and copy it to instance and unzip it in the instance).

```bash
scp -i labsuser.pem <path-to-zipped-code> ubuntu@<instances-public-DNS-name>:/home/ubuntu/
```
- `sudo apt-get install unzip`

- `unzip lab3.zip`

Other way is to clone the lab repo in the instance, we used this method.

- install git in the instance
```bash
sudo apt update
sudo apt install git -y
```

<!-- - init git
```bash
mkdir lab3
cd lab3/
git init
```

- config git with credentials
```bash
git config --global user.name "Your Name"
git config --global user.email "your_email@example.com"
``` -->

- git clone using Personal Access Token (PAT):
```bash
git clone https://username:YOUR_PERSONAL_ACCESS_TOKEN@github.com/umass-cs677-current/spring25-lab3-spring25-lab3-chaitanya1812-rmanimeli.git lab3
```

#### Docker installation
- Using docker as our application is containerized. Installing docker to instance following lab0 instructions.

#### Port
- Our lab application runs on localhost, 5001 port. Now port 5001 of instance needs to be exposed to public. Use command in local terminal:
```bash
aws ec2 authorize-security-group-ingress --group-name default --protocol tcp --port 5001 --cidr 0.0.0.0/0
```

( expose port 6170 to test catalog service testcases form local to this cloud, expose port 6177 to test order service testcases from local to this cloud)

- Use the public DNS / public IP of the instance to connect from local host.

#### Create Image
- As all code is added and required applications are installed, can create an image of this instance to be used again.
(might have to git pull as updates could be made to the application)
```bash
$ aws ec2 create-image --instance-id i-054646de6f19983eb --name 677_lab3
{
    "ImageId": "ami-0f30113222dff4b37"
}
```

This image can be used to setup a cloud system on aws ec2, build script can be used to bring up the application in cloud instance. Separate build scripts available for lab3 and lab3 with paxos cases.

## Answers
- estimate how much benefits does caching provide by comparing the results.

    - with cache latency
    ![with-cache-latencies](with_cache_latency.png)
        - Probability 0%:
            Lookup latency: 30.32ms,
            Order latency: 0.00ms,
            Order retrieval latency: 0.00ms
        - Probability 20.0%:
            Lookup latency: 31.16ms,
            Order latency: 41.45ms,
            Order retrieval latency: 31.14ms
        - Probability 40.0%:
            Lookup latency: 30.81ms,
            Order latency: 41.91ms,
            Order retrieval latency: 33.52ms
        - Probability 60.0%:
            Lookup latency: 30.74ms,
            Order latency: 41.34ms,
            Order retrieval latency: 35.99ms
        - Probability 80.0%:
            Lookup latency: 29.80ms,
            Order latency: 41.20ms,
            Order retrieval latency: 34.91ms
        - Average lookup latency=30.566ms, Average Order latency (when orders are placed)=41.475ms, Average order retrieval latency (when orders are placed)=33.89ms
    - without cache latency
    ![without-cache-latencies](without_cache_latency.png)
        - Probability 0%:
            Lookup latency: 33.96ms,
            Order latency: 0.00ms,
            Order retrieval latency: 0.00ms
    
        - Probability 20.0%:
            Lookup latency: 34.12ms,
            Order latency: 44.10ms,
            Order retrieval latency: 36.56ms
    
        - Probability 40.0%:
            Lookup latency: 37.04ms,
            Order latency: 42.47ms,
            Order retrieval latency: 37.69ms
    
        - Probability 60.0%:
            Lookup latency: 43.54ms,
            Order latency: 50.48ms,
            Order retrieval latency: 47.01ms
    
        - Probability 80.0%:
            Lookup latency: 38.45ms,
            Order latency: 46.96ms,
            Order retrieval latency: 40.93ms

        - Average lookup latency=37.422ms, Average Order latency (when orders are placed)=46.002ms, Average order retrieval latency (when orders are placed)=40.54ms
    
    - observations:
        - With cache enabled, stock lookups maintain consistent 30ms latency at all trade probabilities, order requests latency stay consistent at 40 ms, order retreival requests show gradual increase from 30ms by about 5 ms ( this is possible as order log file size increases with increasing number of order logs and retrieval from this file becomes slow)
        - With cache disabled, average lookup requests latency is higher by about 5ms(there is also increasing latency trend with increasing probability), and order request latency and order retreival latency are higher by about 5 to 10 ms, overall there is increase latency with increasing trade probability.
        - Comparing the results, caching provided about 18% reduction in latency for stock lookups. Also at higher trade probabilities order requests showed higher latency with caching disabled. Overall caching reduced average latency and mainly reduced latency at higher trade probabilities.
        - Also, lookup latency which was significantly lower when running on local machine, when running on cloud showed latencies comparable to other requests.
        - Also order retreival latency increased with increased file size which is because of increased order requests.
- Further, show cache replacement in action by showing what items are cached over time and how items get replaced based on your replacement policy (e.g., LRU). 
    - added to `part4_test_output.md` file.
-  simulate crash failures by killing a random order service replica while the client is running, and then bring it back online after some time. Repeat this experiment several times and make sure that you test the case when the leader is killed. 
    - Can the clients notice the failures? (either during order requests or the final order checking phase) or are they transparent to the clients? 
        - Ans. No, the client doesnt notice the failures, neither during order requests nor during the final order checking phase. Failures are transparent to the client.

    - Do all the order service replicas end up with the same database file?
        - Ans. All the order service replicas end up with complete order log but the sequence of order log could be different. So, the order service replicas end up with different database file.
        But in the case of paxos enabled application, the same order logs are logged to the file and also order logs are all in the same sequence. 

-  Part 5, Paxos: You will further need to show that failures of a order replica does not prevent the others from making progress since the majority of the replicas (2 out of 3) are still up.
    - Output of this is added to `part4_test_output.md` file.