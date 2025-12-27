# official Python base image
FROM python:3.9

# Set working directory
WORKDIR /app

# Copy service code
COPY ./src_paxos/catalog_service /app

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Expose the port
EXPOSE 6170

# command to run the service
CMD ["python", "-u","catalog_service.py"]