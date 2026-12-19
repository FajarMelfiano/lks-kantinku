# Build context: the lambda/ directory
#   docker build -f lambda/ws-api/Dockerfile -t kantin-ws-api lambda/
FROM public.ecr.aws/lambda/python:3.12
COPY common/requirements.txt ${LAMBDA_TASK_ROOT}/requirements.txt
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt
COPY common/kantin_common.py ${LAMBDA_TASK_ROOT}/
COPY ws-api/app.py ${LAMBDA_TASK_ROOT}/
CMD ["app.lambda_handler"]
