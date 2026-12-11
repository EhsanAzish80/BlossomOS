#![cfg(target_os = "linux")]
use blossom_core::{
    ConversationMessage, ConversationRole, GatewayFrameDecoder, GatewayProfile,
    InferenceCancellation, InferenceOutputMode, InferenceRequestId, ModelProfile,
    ModelProviderKind, ModelStreamState, NormalizedCompletion, PrivateGatewayClient,
    ProviderStreamInput, decode_gateway_private_request, encode_gateway_event,
    encode_gateway_hello,
};
use std::{
    io::{Read, Write},
    os::unix::net::UnixListener,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

#[test]
fn text_client_sends_no_tools_and_returns_only_text() {
    let path = std::env::temp_dir().join(format!(
        "chat-wire-{}-{}.sock",
        std::process::id(),
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    let listener = UnixListener::bind(&path).unwrap();
    let server = std::thread::spawn(move || {
        let (mut stream, _) = listener.accept().unwrap();
        stream
            .set_read_timeout(Some(Duration::from_secs(5)))
            .unwrap();
        stream
            .write_all(
                &encode_gateway_hello(
                    GatewayProfile::LlamaCppCpuV1,
                    &"a".repeat(64),
                    "chat-wire-test",
                )
                .unwrap(),
            )
            .unwrap();
        let mut decoder = GatewayFrameDecoder::default();
        let mut buffer = [0; 4096];
        let frame = loop {
            let n = stream.read(&mut buffer).unwrap();
            assert!(n > 0);
            if let Some(f) = decoder.push(&buffer[..n]).unwrap().into_iter().next() {
                break f;
            }
        };
        let request = decode_gateway_private_request(
            &frame,
            ModelProviderKind::LlamaCpp,
            ModelProfile::parse("fixture:1".into()).unwrap(),
        )
        .unwrap();
        assert_eq!(request.output_mode(), InferenceOutputMode::Text);
        assert!(request.intents().is_empty());
        let mut state = ModelStreamState::new(&request, InferenceCancellation::new());
        for (sequence, input) in [
            ProviderStreamInput::Started,
            ProviderStreamInput::TextDelta("This is text, not an executed command.".into()),
            ProviderStreamInput::Finished,
        ]
        .into_iter()
        .enumerate()
        {
            let event = state.apply(sequence as u64, input).unwrap();
            stream
                .write_all(&encode_gateway_event(&event).unwrap())
                .unwrap();
        }
    });
    let client = PrivateGatewayClient::connect_at(
        &path,
        nix::unistd::geteuid().as_raw(),
        nix::unistd::getegid().as_raw(),
        GatewayProfile::LlamaCppCpuV1,
    )
    .unwrap();
    let result = client
        .infer_text(
            &InferenceRequestId::parse("chat-wire-1".into()).unwrap(),
            &[ConversationMessage::new(ConversationRole::User, "Hello".into()).unwrap()],
            30000,
        )
        .unwrap();
    assert_eq!(
        result,
        NormalizedCompletion::Text {
            content: "This is text, not an executed command.".into()
        }
    );
    server.join().unwrap();
    std::fs::remove_file(path).unwrap();
}
