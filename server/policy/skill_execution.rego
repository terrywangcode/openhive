package openhive.skill

default decision := {
  "allow": true,
  "reason": "",
  "rule_id": "allow.default",
}

scout_allowed := {"run_skill", "send_message", "write_feedback", "recall_memory"}
checked_tools := {"query_data", "run_skill"}

decision := {"allow": false, "reason": msg, "rule_id": "role.scout_whitelist"} if {
  input.agent_role == "scout"
  not input.tool_name in scout_allowed
  allowed := sort([tool | tool := scout_allowed[_]])
  msg := sprintf(
    "Role whitelist: tool %q is not permitted for Scout agents. Allowed: %v",
    [input.tool_name, allowed],
  )
}

decision := {"allow": false, "reason": msg, "rule_id": "args.destructive_sql"} if {
  not role_whitelist_blocked
  input.tool_name in checked_tools
  match := regex.find_n(`(?i)\b(DELETE|DROP|UPDATE|ALTER|TRUNCATE)\b`, input.args_text, 1)[0]
  msg := sprintf(
    "Unsafe SQL keyword %q detected in arguments for %q. Forbidden: DELETE, DROP, UPDATE, ALTER, TRUNCATE.",
    [match, input.tool_name],
  )
}

decision := {"allow": false, "reason": msg, "rule_id": "rate.tool_call_window"} if {
  not role_whitelist_blocked
  not destructive_sql_blocked
  input.rate.current_count >= input.rate.max_calls
  msg := sprintf(
    "Rate limit exceeded for tool %q: max %v calls per %v s per agent.",
    [input.tool_name, input.rate.max_calls, input.rate.window_seconds],
  )
}

role_whitelist_blocked if {
  input.agent_role == "scout"
  not input.tool_name in scout_allowed
}

destructive_sql_blocked if {
  input.tool_name in checked_tools
  regex.match(`(?i)\b(DELETE|DROP|UPDATE|ALTER|TRUNCATE)\b`, input.args_text)
}
