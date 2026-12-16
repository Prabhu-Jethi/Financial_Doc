# DocIntel deployment

The live demo uses Vercel, Docker on EC2, and Supabase PostgreSQL, Auth and private Storage. Keep EC2 running while sharing the demo. Deploy the HTTPS endpoint **before** publishing the new frontend. Its proxy refuses to forward tokens over an insecure public connection.

On 16 December 2026, [the production job](https://github.com/Prabhu-Jethi/Financial_Doc/actions/runs/49755007044/job/153423862668) deployed `12d7395` behind Caddy on an Elastic IP. Vercel uses the same revision and the HTTPS backend origin. The billing stack and EC2 termination protection are active. The [screenshots](../README.md#demo-preview) and [walkthrough](../docs/media/docintel-walkthrough.mp4) are available if the demo is unavailable.

## Billing

Run the read-only report with Python and AWS CLI v2 using the same profile you authenticated with `aws login`. Cost Explorer API requests may incur charges. The report groups month-to-date unblended costs by service and usage type, excluding refunds and credits. It also attempts to read plan expiry, credit balance and the existing service monitor ARN. These figures cover the AWS account. Review model, Vercel and Supabase usage separately.

```sh
python deploy/cost_report.py --profile docintel
aws cloudformation describe-stacks --profile docintel --region ap-southeast-2 \
  --stack-name docintel-billing --query 'Stacks[0].StackStatus'
```

The `docintel-billing` stack owns its service monitor. Keep `CreateServiceMonitor=true` on updates and leave `ServiceMonitorArn` empty. The two recipients match the existing zero-spend budget at setup time. Subscriber changes to that budget do not propagate automatically. Keep addresses outside Git. To update the stack, supply both addresses through local environment variables.

```sh
aws cloudformation deploy --profile docintel --region ap-southeast-2 --stack-name docintel-billing \
  --template-file deploy/billing.yml --no-fail-on-empty-changeset \
  --parameter-overrides AlertEmail="${ALERT_EMAIL:?}" SecondAlertEmail="${SECOND_ALERT_EMAIL:?}" CreateServiceMonitor=true
```

For a new account that already has a service monitor, supply its ARN as `ServiceMonitorArn` instead of creating a second one. `SecondAlertEmail` is optional for a new stack. The template sends account-wide spending alerts above $5 and $10 before credits and refunds, a forecast alert above $10 and daily anomaly emails for impacts of at least $5. A forecast can be unavailable when there is little usage history. Alerts do not stop workloads or cap spending.

## Recovery and log retention

Keep termination protection enabled. Before retiring an instance, restore a backup in an isolated environment, verify the backend starts, check database readiness and retrieve a known test PDF from private Supabase Storage. Record the tested image revision, configuration recovery method and results. An EC2 backup alone cannot restore the Supabase database or stored files. Never add the live environment, credentials, private keys or backups to Git.

The current EC2 service writes local Docker logs. No CloudWatch log group was present in the deployment region during the audit. FastAPI and Caddy each rotate up to three 10 MiB files. If CloudWatch forwarding is added later, configure retention for the exact application group. Check the group name and the impact on older events before applying this seven-day example.

```sh
aws logs put-retention-policy --profile docintel --region ap-southeast-2 \
  --log-group-name "${DOCINTEL_LOG_GROUP:?}" --retention-in-days 7
```

## One-time migration from the original port 8000 deployment

The live host has already completed this migration. For routine releases, use the [release checks](#release-checks-and-recovery) below. Keep the Caddy certificate volumes between releases.

1. Back up the existing host configuration and verify that `~/Financial_Doc/backend/.env` belongs to the deployment user with mode `0600`. Confirm that the host can run both containers during a release. Verify Systems Manager access first so you can recover even if the SSH address changes.
2. Choose a stable API hostname or an Elastic IPv4 address. [AWS releases the original public IPv4 address](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-instance-addressing.html) when replacing it on the primary interface. Do not treat that address as a rollback target. Prepare Vercel and GitHub access and plan a maintenance window first. Check [public IPv4 pricing](https://aws.amazon.com/vpc/pricing/) before allocation. If uninterrupted access is essential, keep the current route until a second endpoint is independently verified.
3. Prepare an ingress group in the instance's region and VPC. Use a trusted administrator address and a deployment runner with fixed outbound IPv4. Both variables must be individual addresses with a `/32` suffix. When using the same address, leave the runner variable empty.

```sh
aws cloudformation deploy --profile docintel --region "$AWS_REGION" --stack-name docintel-network \
  --template-file deploy/network.yml \
  --parameter-overrides VpcId="$VPC_ID" AdminIPv4="$ADMIN_CIDR" RunnerIPv4="$RUNNER_CIDR"
```

4. Attach the output security group to the intended instance. Verify a fresh administrative session and runner access before retiring previous SSH rules. AWS combines permissions across all attached groups. Verify that TCP 80 and 443 reach Caddy. Keep the legacy route available only until the HTTPS transition succeeds. Close public ingress to ports 8000, 18001 and 18002 across all groups after the transition.
5. On the Ubuntu EC2 host, run the bootstrap from this checkout with Docker, Bash, curl and flock available. It expects the original `docintel-api` on port 8000 and free ports 80/443. Supply the actual hostname pointing to this EC2 instance or its associated Elastic IPv4 address. For a literal address Caddy uses the [Let's Encrypt short-lived certificate profile](https://letsencrypt.org/2026/01/15/6day-and-ip-general-availability). Keep the challenge ports available for renewal. Caddy stores certificates in Docker volumes and reaches the API on loopback. The admin listener stays on localhost.

```sh
export API_DOMAIN=api.example.org
bash deploy/enable-https.sh
curl -fsS "https://$API_DOMAIN/health/ready"
```

6. Replace the example hostname with the real name. Set Vercel's server-only `FASTAPI_BASE_URL` to that HTTPS origin without a path for production and any connected previews. Redeploy the existing frontend and confirm that `/api/health` reports `active_engine=fastapi_live` and `database_ready.database=connected`. An HTTP 200 alone can indicate fallback mode.
7. Update GitHub Actions `EC2_HOST` to the current SSH hostname or address. `EC2_SSH_KEY` authenticates the deployment user. The `EC2_KNOWN_HOSTS` entry uses the fixed alias `docintel-ec2 ssh-ed25519 <public-key>` so an IP change preserves the pin. Verify a replacement key independently via Systems Manager before updating it. Set `DEPLOY_RUNNER` to a trusted Linux runner label with a fixed outbound address matching the SSH rule. The runner needs Git, GitHub CLI and OpenSSH. Standard GitHub-hosted runners use varying addresses. Verify runner access before restricting SSH.
8. Confirm `original-documents` is private and permits 30 MiB PDFs. Only server-authorized signed writes should reach `incoming/`. Keep the Supabase service key on FastAPI. For a staged rollout, deploy the backend before promoting the new frontend. Vercel Git deployments have their own schedule, so hold frontend promotion until the API is ready.

## Release checks and recovery

If deployment fails before the image build, check the deployment user's access to `~/Financial_Doc/backend/.env`, the files `~/.docintel-proxy/Caddyfile` and `~/.docintel-proxy/upstream.caddy`, and the running `docintel-proxy` container. If a provisioned host loses its proxy configuration, restore it with the correct active upstream. The first-time bootstrap assumes the original port 8000 container.

The production job runs on pushes to main after backend, frontend and Docker checks. It sends the tested Git archive without updating or overwriting the server checkout. The host builds a commit-tagged image, checks the candidate's database readiness on loopback, reloads Caddy and verifies HTTPS. Failed checks keep or restore the old route. After a successful check the old server gets up to five minutes to drain. Long-running uploads still use in-process background work. Avoid switching during large ingestions.

Run `bash deploy/test-deploy.sh` from the repository root to simulate failure and success without touching Docker. For a manual rollback after a successful release, revert the release on main through the usual reviewed workflow. If Caddy cannot reload during recovery, inspect both containers and `~/.docintel-proxy/previous.config` and `previous.upstream` before removing anything.

Verify a guest SEC query, a signed-in PDF larger than 4.5 MB, status polling, citation viewing and access denial from a different account using non-sensitive test data. The browser sends file bytes to Supabase. The API streams the staged file into a bounded temporary file, validates it, deduplicates per user and stores the verified original before reporting readiness. Later upload requests sweep up to 20 abandoned staging files older than 24 hours. The cleanup query needs read access to Supabase storage metadata. Storage deletion uses the Storage API.
