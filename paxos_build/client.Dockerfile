# Use a platform-agnostic base image
FROM python:3.9-slim

# Set working directory
WORKDIR /lab3

# Copy service code
COPY ./src_paxos/client /lab3/src_paxos/client
COPY ./src_paxos/test /lab3/src_paxos/test

# Install dependencies
RUN pip install matplotlib

# Default command
CMD ["sleep", "infinity"]