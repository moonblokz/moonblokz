import sys,re
f=sys.argv[1]+'/src/rx_handler.rs'; s=open(f).read()
i=s.index("    #[test]\n    fn probe_one_forged"); head,t=s[:i],s[i:]
t=re.sub(r"    #\[test\]\n    fn (probe_\w+)\(\) \{\n        embassy_futures::block_on\((rig\(.*?\n        \}\))\);\n    \}", lambda m:"    async fn a_%s() {\n        %s.await;\n    }"%(m[1],m[2]), t, flags=re.S)
t=t.replace("assert_eq!(blocks(&r), 1);","say(format!(\"blocks delivered: {}\", blocks(&r)));").replace('assert!(seen[0] > 0 && seen[1] > 0, "requests per message {seen:?}");','say(format!("requests per message in 6.5 s: {seen:?}"));')
t=t.rstrip(); assert t.endswith('}')
t=t[:-1]+'''
    static OUT: std::sync::OnceLock<std::sync::mpsc::Sender<String>> = std::sync::OnceLock::new();
    fn say(s: String) { OUT.get().unwrap().send(s).unwrap(); }
    #[embassy_executor::task]
    async fn all() {
        a_probe_one_forged_total_does_not_drop_the_block().await;
        a_probe_full_buffer_keeps_the_message_being_received().await;
        a_probe_missing_parts_request_ends_and_rotates().await;
        // control: the same block without interference
        rig(200, |r| async move { let m = RadioMessage::add_block_with(3, 5, &[7; 500]); for i in 0..3 { feed(&r, of(&m, i)).await; } say(format!("control, blocks delivered: {}", blocks(&r))); }).await;
    }
    #[test]
    fn probe_task() {
        let (tx, rx) = std::sync::mpsc::channel(); OUT.set(tx).unwrap();
        std::thread::spawn(|| { let e: &'static mut embassy_executor::Executor = Box::leak(Box::new(embassy_executor::Executor::new())); e.run(|s| s.spawn(all()).unwrap()) });
        for _ in 0..4 { println!("RESULT {}", rx.recv_timeout(std::time::Duration::from_secs(20)).unwrap()); }
    }
}
'''
open(f,'w').write(head+t)
