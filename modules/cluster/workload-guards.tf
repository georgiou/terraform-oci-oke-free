# Data only: the cluster root never needs a Kubernetes provider or cluster-admin.
locals {
  guard_storage = try(local.s.workload_cost_guards.storage, {})
  guard_classes = try(sort(distinct(local.s.workload_cost_guards.allowed_lb_classes)), [])
  guard_rules = {
    oke-no-cloud-loadbalancers = {
      resource   = "services"
      expression = "!has(object.spec.type) || object.spec.type != 'LoadBalancer' || (has(object.spec.loadBalancerClass) && object.spec.loadBalancerClass in ${jsonencode(local.guard_classes)})"
      message    = "Cloud load balancers are disabled unless their explicit loadBalancerClass is allowlisted."
    }
    oke-budgeted-pvc-namespaces = {
      resource   = "persistentvolumeclaims"
      expression = "request.namespace in ${jsonencode(keys(local.guard_storage))} || (request.operation == 'UPDATE' && object.spec.resources.requests == oldObject.spec.resources.requests)"
      message    = "PVC creation and resizing require a namespace with an allocated OKE storage budget."
    }
  }
  admission_api = "admissionregistration.k8s.io/v1"
}

output "workload_cost_guards" {
  description = "Opt-in Kubernetes List for post-cluster review and installation (null when not configured). Quotas precede policies and bindings."
  value = local.s.workload_cost_guards == null ? null : {
    apiVersion = "v1"
    kind       = "List"
    items = concat(
      [for ns, b in local.guard_storage : {
        apiVersion = "v1", kind = "ResourceQuota"
        metadata   = { name = "oke-app-storage", namespace = ns }
        spec       = { hard = { "requests.storage" = "${b.gb}G", persistentvolumeclaims = tostring(b.claims) } }
      }],
      [for name, rule in local.guard_rules : {
        apiVersion = local.admission_api, kind = "ValidatingAdmissionPolicy", metadata = { name = name }
        spec = {
          failurePolicy = "Fail"
          matchConstraints = { resourceRules = [{
            apiGroups = [""], apiVersions = ["v1"], operations = ["CREATE", "UPDATE"], resources = [rule.resource]
          }] }
          validations = [{ expression = rule.expression, message = rule.message }]
        }
      }],
      [for name in keys(local.guard_rules) : {
        apiVersion = local.admission_api, kind = "ValidatingAdmissionPolicyBinding", metadata = { name = name }
        spec       = { policyName = name, validationActions = ["Deny"] }
      }]
    )
  }
}
