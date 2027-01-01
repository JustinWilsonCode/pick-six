#!/usr/bin/env bash
# Runs deploy/deploy.sh on the server for this commit, through AWS Systems Manager, and
# waits for the result. Used by the CI workflow.
set -euo pipefail

# Systems Manager runs commands as root; the site belongs to the ubuntu user
command="sudo -H -u ubuntu bash /home/ubuntu/pick-six/deploy/deploy.sh $GITHUB_SHA"
id=$(aws ssm send-command --instance-ids "$INSTANCE_ID" --document-name AWS-RunShellScript \
    --parameters "{\"commands\": [\"$command\"]}" --query Command.CommandId --output text)

result() {
    aws ssm get-command-invocation --command-id "$id" --instance-id "$INSTANCE_ID" \
        --query "$1" --output text
}

status=Pending
for _ in $(seq 120); do # up to 10 minutes
    sleep 5
    # the command isn't listed for the first moment; an error that lasts is shown below
    status=$(result Status 2>/dev/null || echo Pending)
    case $status in
    Pending | InProgress | Delayed) ;;
    *) break ;;
    esac
done

result StandardOutputContent
result StandardErrorContent >&2
echo "the server reports: $status"
[ "$status" = Success ]
