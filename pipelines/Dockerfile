# The official image already contains psycopg and boto3. Keep the workbook reader pinned.
FROM apache/airflow:3.4.1-python3.12@sha256:b988b8debfe3aa993395fb5d276547e50c0e4dd38f53ecac457cb38586b8e3e7
RUN pip install --no-cache-dir openpyxl==3.1.5 et-xmlfile==2.0.0
ENV PYTHONPATH=/opt/phase3 AIRFLOW__CORE__DAGS_FOLDER=/opt/phase3/dags
COPY --chown=airflow:root . /opt/phase3/
