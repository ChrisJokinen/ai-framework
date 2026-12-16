# Local vs SaaS

## Shared core

Both local and SaaS modes should rely on the same conceptual model for:
- project knowledge
- `.ai-spec`
- orchestration states
- semantic change analysis
- verification requirements
- drift detection

## Local mode

Local mode is the primary development assumption in early phases.
It must support private repositories without requiring full source upload to a hosted platform.

Likely local responsibilities:
- repository access
- project investigation
- evidence capture
- question generation
- provider selection
- semantic analysis execution
- verification execution

## SaaS mode

The SaaS may eventually add:
- project onboarding
- hosted history and collaboration
- team workflows and policies
- enterprise controls
- repository/CI integrations

## Boundary rule

If a capability is fundamental to understanding software semantics, it belongs in the shared core first.
If a capability is primarily about hosting, collaboration, policy management, or multi-tenant operations, it belongs in the SaaS layer.
