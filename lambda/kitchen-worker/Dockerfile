# Build context: the lambda/ directory
#   docker build -f lambda/kitchen-worker/Dockerfile -t kantin-kitchen-worker lambda/
FROM public.ecr.aws/lambda/python:3.12
COPY common/requirements.txt ${LAMBDA_TASK_ROOT}/requirements.txt
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt
COPY common/kantin_common.py ${LAMBDA_TASK_ROOT}/
COPY kitchen_worker/app.py ${LAMBDA_TASK_ROOT}/
CMD ["app.lambda_handler"]
