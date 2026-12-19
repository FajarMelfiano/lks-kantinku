# Build context: the lambda/ directory
#   docker build -f lambda/order-api/Dockerfile -t kantin-order-api lambda/
FROM public.ecr.aws/lambda/python:3.12
COPY common/requirements.txt ${LAMBDA_TASK_ROOT}/requirements.txt
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt
COPY common/kantin_common.py ${LAMBDA_TASK_ROOT}/
COPY order-api/app.py ${LAMBDA_TASK_ROOT}/
CMD ["app.handler"]
