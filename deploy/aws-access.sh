#!/usr/bin/env bash
# Run once in AWS CloudShell, to let GitHub Actions deploy to the server:
#   bash aws-access.sh <instance id>
# It is safe to run again.
set -euo pipefail
instance="${1:?usage: bash aws-access.sh <instance id>}"
[[ $instance =~ ^i-[0-9a-f]+$ ]] || { echo "not an instance ID: $instance" >&2; exit 1; }
region=us-east-2
# only this repository's "production" environment may sign in. The numbers are GitHub's
# permanent IDs for the owner and the repository, which it includes in what it sends
subject="repo:JustinWilsonCode@200533792/pick-six@1515795918:environment:production"
github=token.actions.githubusercontent.com
account=$(aws sts get-caller-identity --query Account --output text)
provider="arn:aws:iam::$account:oidc-provider/$github"

# 1. tell AWS to accept sign-ins from GitHub Actions (one per AWS account)
aws iam get-open-id-connect-provider --open-id-connect-provider-arn "$provider" >/dev/null 2>&1 ||
    aws iam create-open-id-connect-provider --url "https://$github" \
        --client-id-list sts.amazonaws.com >/dev/null

# 2. the role GitHub takes on: it can run commands on this one server and read the result
trust='{"Version": "2012-10-17", "Statement": [{
    "Effect": "Allow",
    "Principal": {"Federated": "'"$provider"'"},
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {"StringEquals": {
        "'"$github"':aud": "sts.amazonaws.com",
        "'"$github"':sub": "'"$subject"'"
    }}
}]}'
aws iam get-role --role-name pick-six-deploy >/dev/null 2>&1 ||
    aws iam create-role --role-name pick-six-deploy --assume-role-policy-document "$trust" >/dev/null
aws iam update-assume-role-policy --role-name pick-six-deploy --policy-document "$trust"
aws iam put-role-policy --role-name pick-six-deploy --policy-name run-deploy --policy-document '{
    "Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": "ssm:SendCommand", "Resource": [
            "arn:aws:ec2:'"$region:$account"':instance/'"$instance"'",
            "arn:aws:ssm:'"$region"'::document/AWS-RunShellScript"
        ]},
        {"Effect": "Allow", "Action": "ssm:GetCommandInvocation", "Resource": "*"}
    ]}'

# 3. let the server receive those commands, through the agent Ubuntu already runs
aws iam get-role --role-name pick-six-server >/dev/null 2>&1 ||
    aws iam create-role --role-name pick-six-server --assume-role-policy-document '{
        "Version": "2012-10-17", "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "ec2.amazonaws.com"},
            "Action": "sts:AssumeRole"
        }]}' >/dev/null
aws iam attach-role-policy --role-name pick-six-server \
    --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam get-instance-profile --instance-profile-name pick-six-server >/dev/null 2>&1 ||
    aws iam create-instance-profile --instance-profile-name pick-six-server >/dev/null
in_profile=$(aws iam get-instance-profile --instance-profile-name pick-six-server \
    --query 'InstanceProfile.Roles[0].RoleName' --output text)
if [ "$in_profile" = None ]; then
    aws iam add-role-to-instance-profile --instance-profile-name pick-six-server \
        --role-name pick-six-server
    sleep 15 # a new profile takes a moment to be usable
fi
current=$(aws ec2 describe-iam-instance-profile-associations --region "$region" \
    --filters "Name=instance-id,Values=$instance" "Name=state,Values=associating,associated" \
    --query 'IamInstanceProfileAssociations[0].IamInstanceProfile.Arn' --output text)
case $current in
None)
    aws ec2 associate-iam-instance-profile --region "$region" --instance-id "$instance" \
        --iam-instance-profile Name=pick-six-server >/dev/null
    ;;
*/pick-six-server) ;; # already done
*)
    echo "the server already has another role ($current). Nothing was changed on it." >&2
    exit 1
    ;;
esac

# only the server itself may use that role, not the containers running on it
aws ec2 modify-instance-metadata-options --region "$region" --instance-id "$instance" \
    --http-tokens required --http-put-response-hop-limit 1 >/dev/null

echo "waiting for the server to connect to Systems Manager..."
online=
for _ in $(seq 30); do # up to 5 minutes
    online=$(aws ssm describe-instance-information --region "$region" \
        --filters "Key=InstanceIds,Values=$instance" \
        --query 'InstanceInformationList[0].PingStatus' --output text)
    [ "$online" = Online ] && break
    sleep 10
done
if [ "$online" != Online ]; then
    echo "it hasn't connected. Reboot the server, then run this script again." >&2
    exit 1
fi

echo "done. The role to give GitHub: arn:aws:iam::$account:role/pick-six-deploy"
