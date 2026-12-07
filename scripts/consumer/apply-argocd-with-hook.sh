#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
cd "$ROOT"
stack=stacks/argocd
hook=$stack/post-apply
tofu=${TOFU:-tofu}
[[ ${CI:-} != true ]] || die 'apply-argocd is local only'
[[ -s $stack/tfplan ]] || die 'No saved plan: run make plan-argocd and review it first.'
[[ -f $hook && -x $hook ]] || die "$hook must be executable"

# Don't trust current-context, a fresh state lookup, or overrides in the apply
# shell. Read just the two non-secret target inputs. Never log/store plan JSON.
target=$("$tofu" -chdir="$stack" show -json -var-file="$SETTINGS" tfplan |
  jq -ce '[.variables.kube_context.value, .variables.kubeconfig_path.value] |
    select(all(.[]; type == "string" and length > 0))') || die 'Cannot read the kube target from the saved Argo plan; replan before applying.'
context=$(jq -r '.[0]' <<<"$target")
config=$(jq -r '.[1]' <<<"$target")
case $config in
  '~/'*) config="$HOME/${config:2}" ;;
  /*) ;;
  *) die 'Replan with an absolute kubeconfig path before running the post-apply hook.' ;;
esac
printf 'After apply: %s (context: %s)\n' "$hook" "$context"
# OpenTofu rejects conflicting TF_VAR overrides even for a saved plan.
# Let the saved inputs govern the apply, then export them for the hook.
unset TF_VAR_kube_context TF_VAR_kubeconfig_path
"$tofu" -chdir="$stack" apply tfplan
rm -f "$stack/tfplan"  # consumed even if the separate hook fails

export TF_VAR_kube_context="$context" TF_VAR_kubeconfig_path="$config"
unset TF_VAR_state_passphrase AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
"$hook" || die 'OpenTofu apply succeeded, but the Argo post-apply hook failed. Fix the error, then run make plan-argocd and make apply-argocd again; a no-change plan is sufficient.'
