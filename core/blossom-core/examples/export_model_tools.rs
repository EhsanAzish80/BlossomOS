fn main() {
    let tools: Vec<_> = blossom_core::TurnIntentCatalogue::folder_agent_for_qualification()
        .unwrap()
        .iter()
        .map(|intent| serde_json::json!({"type":"function","function":intent.create_qualification_definition()}))
        .collect();
    println!(
        "{}",
        serde_json::json!({"tools":tools,"tool_system":blossom_core::model_runtime::TOOL_SYSTEM_PROMPT_V2,"folder_roots":blossom_core::folder_tools::ROOT_NAMES,"tool_prompt_version":blossom_core::model_runtime::TOOL_PROMPT_VERSION,"tool_prompt_iteration":blossom_core::model_runtime::TOOL_PROMPT_ITERATION})
    );
}
