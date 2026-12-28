FROM postgres:19-alpine
RUN apk add --no-cache python3
WORKDIR /app
COPY pgbackup.py .
ENTRYPOINT ["python3", "/app/pgbackup.py"]
