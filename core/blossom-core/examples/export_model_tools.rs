fn main() {
    let tools: Vec<_> = blossom_core::TurnIntentCatalogue::workspace_agent()
        .unwrap()
        .iter()
        .map(|intent| serde_json::json!({"type":"function","function":intent.definition()}))
        .collect();
    println!(
        "{}",
        serde_json::json!({"tools":tools,"tool_system":blossom_core::model_runtime::TOOL_SYSTEM_PROMPT})
    );
}
