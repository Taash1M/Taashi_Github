# Kafka Connect with the Debezium PostgreSQL connector, built from the official Kafka image.
FROM apache/kafka:4.1.1
USER root
ARG DEBEZIUM_VERSION=3.8.0.Final
ADD https://repo1.maven.org/maven2/io/debezium/debezium-connector-postgres/${DEBEZIUM_VERSION}/debezium-connector-postgres-${DEBEZIUM_VERSION}-plugin.tar.gz /tmp/debezium.tar.gz
RUN mkdir -p /opt/connect-plugins && tar -xzf /tmp/debezium.tar.gz -C /opt/connect-plugins && rm /tmp/debezium.tar.gz
COPY connect-distributed.properties /opt/kafka/config/connect-cdc.properties
USER appuser
EXPOSE 8083
CMD ["/opt/kafka/bin/connect-distributed.sh", "/opt/kafka/config/connect-cdc.properties"]
