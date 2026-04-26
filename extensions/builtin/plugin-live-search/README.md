# Governed Live Search

This built-in plugin represents OpenHive's optional first-class live-search
capability pack.

It keeps live retrieval in a governed tool surface instead of a skill
subprocess so the runtime can preserve:

- a typed `search_live` request and response contract
- normalized source-backed result payloads
- provider abstraction and audit events
- deterministic fixture coverage alongside provider-backed Tavily proof

Current truth boundary:

- `search_live` is a first-class governed tool
- deterministic fixture coverage exists in-repo
- provider-backed proof is currently Tavily-based
- built-in packaging does not, by itself, broaden search-provider or runtime
  scope claims
