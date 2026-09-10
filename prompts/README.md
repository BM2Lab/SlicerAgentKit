# prompts/ — versioned layer prompts

YAML/MD prompts for L1–L4. Pin an id in agent run manifests when changing.

| dir | layer | seed from (sibling eval) |
|-----|-------|---------------------------|
| `l1/` | concepts | `agent_decompose/prompts/graph_tool_regions.yaml` |
| `l2/` | keep-N / triage | `agent_gate_refine/prompts/system_prompt_v6.yaml` |
| `l3/` | overseg trim | Voronoi is geometric; point-drop prompts optional |
| `l4/` | nnI gate | `agent_nni_gate/prompts/system_prompt_v1.yaml` |

Copy prompts in deliberately (co-evolution), do not symlink forever.
