#!/usr/bin/env bash
# Installs and registers a GitHub Actions self-hosted runner on Amazon Linux 2023.
# Run as ec2-user on kantin-runner-1 and kantin-runner-2:
#   export GITHUB_REPO_URL=https://github.com/<owner>/<repo>
#   export RUNNER_TOKEN=<registration token from Settings > Actions > Runners > New self-hosted runner>
#   export RUNNER_NAME=kantin-runner-1
#   bash setup-runner.sh
set -euo pipefail
: "${GITHUB_REPO_URL:?set GITHUB_REPO_URL}"
: "${RUNNER_TOKEN:?set RUNNER_TOKEN}"
: "${RUNNER_NAME:?set RUNNER_NAME}"
RUNNER_LABELS="${RUNNER_LABELS:-kantin,${RUNNER_NAME}}"

echo "==> Installing Docker, Git, jq, zip, Python and runner dependencies"
sudo dnf install -y docker git jq zip unzip tar libicu python3.12 python3.12-pip postgresql16
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

echo "==> Checking the AWS CLI (credentials come from the LabInstanceProfile)"
aws --version
aws sts get-caller-identity --query Arn --output text

echo "==> Downloading the latest GitHub Actions runner"
VERSION=$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest | jq -r .tag_name | sed 's/^v//')
mkdir -p "$HOME/actions-runner" && cd "$HOME/actions-runner"
curl -fsSL -o runner.tar.gz "https://github.com/actions/runner/releases/download/v${VERSION}/actions-runner-linux-x64-${VERSION}.tar.gz"
tar xzf runner.tar.gz && rm runner.tar.gz

echo "==> Registering ${RUNNER_NAME} with labels ${RUNNER_LABELS}"
./config.sh --unattended --url "$GITHUB_REPO_URL" --token "$RUNNER_TOKEN" \
  --name "$RUNNER_NAME" --labels "$RUNNER_LABELS" --work _work --replace

echo "==> Installing the runner as a systemd service"
sudo ./svc.sh install "$USER"
sudo ./svc.sh start
sudo ./svc.sh status --no-pager | head -5
echo "Runner ${RUNNER_NAME} is online. Log out and in again so the docker group applies to new shells."
