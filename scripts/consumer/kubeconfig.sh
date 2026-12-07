#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
cluster_id=$("${TOFU:-tofu}" -chdir="$ROOT/stacks/cluster" output -var-file="$SETTINGS" -raw cluster_id) ||
  die 'Cannot read cluster_id. Check your state session and run make init-cluster if needed.'
[[ "$cluster_id" == ocid1.cluster.* ]] || die "no cluster in state"

# Read the existing config only. Context names can be renamed, so match the
# cluster ID used by the OCI auth plugin rather than a suffix or current-context.
if [[ ${1:-} == --resolve-context ]]; then
  kubectl --kubeconfig "${2:?expected kubeconfig path}" config view -o json | jq -er --arg id "$cluster_id" '
    [.users[]? | .user.exec as $e | ($e.args // []) as $args |
      select((($e.command // "") | split("/") | last) == "oci" and
             ($args | index(["ce", "cluster", "generate-token"])) != null and
             ($args | index(["--cluster-id", $id])) != null) | .name] as $users |
    [.contexts[]? | .context.user as $u | select(($users | index($u)) != null) | .name] |
    if length == 1 then .[0]
    elif length == 0 then error("No matching OKE context. Run make kubeconfig or set TF_VAR_kube_context explicitly.")
    else error("Multiple matching OKE contexts. Set TF_VAR_kube_context explicitly.") end'
  exit
fi

profile=$(setting oci_profile); profile=${profile:-DEFAULT}
auth=$(oci_auth_mode "$profile" "$(setting oci_auth)")
region=$(setting region)
# Existing output records the endpoint choice. Extract only that choice; do
# not execute the shell command stored in state or inherit its CI profile.
command=$("${TOFU:-tofu}" -chdir="$ROOT/stacks/cluster" output -var-file="$SETTINGS" -raw kubeconfig_command)
case "$command" in
  *' --kube-endpoint PRIVATE_ENDPOINT '*) endpoint=PRIVATE_ENDPOINT ;;
  *' --kube-endpoint PUBLIC_ENDPOINT '*) endpoint=PUBLIC_ENDPOINT ;;
  *) die "could not determine the Kubernetes API endpoint from state" ;;
esac
oci ce cluster create-kubeconfig --cluster-id "$cluster_id" --region "$region" \
  --token-version 2.0.0 --kube-endpoint "$endpoint" --file "$HOME/.kube/config" \
  --profile "$profile" --auth "$auth" --with-auth-context
