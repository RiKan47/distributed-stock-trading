# official Python base image
FROM python:3.9

# Set working directory
WORKDIR /app

# Copy service code
COPY ./src_paxos/frontend_service /app

# Expose port
EXPOSE 5000

# command to run the service
CMD ["python", "-u", "frontend_service.py"]
