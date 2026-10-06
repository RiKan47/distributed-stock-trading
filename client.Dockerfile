# Use a platform-agnostic base image
FROM python:3.9-slim

# Set working directory
WORKDIR /lab3

# Copy service code
COPY src/client /lab3/src/client
COPY src/test /lab3/src/test

# Install dependencies
RUN pip install matplotlib

# Default command
CMD ["sleep", "infinity"]