"""After probe_finished.py: lets PROBE_EVICT choose what a full fragment buffer drops (question 3 of Story 12.17).

  python3 -I probe_evict.py <the same copy>
Needs the library of commit c314f1b; since DEC-714 the code has rule d.
a  as built first: the message with the oldest fragment; a request renews its age
b  the same, but a request does not renew it, as before the story
c  incomplete messages first, complete ones last; age as in a
e  as c, but a request does not renew the age
d  as c, and of the incomplete ones the one asked for most often first
In the losses of the fragments, 14 is a complete block, 6 an incomplete one (probe_finished.py counts by the new packet).
"""
import sys
p = sys.argv[1] + "/crates/moonblokz-radio-lib/src/rx_handler.rs"
s = open(p).read()
for old, new, n in [
    ("    /// When it arrived, or when", "    arrived: Instant,\n    /// When it arrived, or when", 1),
    ("                since: Instant::now(),\n", "                since: Instant::now(),\n                arrived: Instant::now(),\n", 1),
    ("            crate::probe::lost(crate::probe::BUF, packet.message_type());\n", "", 1),
    (".min_by_key(|(_, item)| item.since)\n", """.min_by_key(|(_, item)| {
                    static RULE: std::sync::OnceLock<String> = std::sync::OnceLock::new();
                    let rule = RULE.get_or_init(|| std::env::var("PROBE_EVICT").unwrap_or("a".into()));
                    let complete = self.is_complete(&item.packet);
                    let asked = self.fragments(&item.packet).map(|(_, i)| i.requests).min().unwrap_or(0);
                    match rule.as_str() {
                        "b" => (false, 0, item.arrived),
                        "e" => (complete, 0, item.arrived),
                        "c" => (complete, 0, item.since),
                        "d" => (complete, u8::MAX - asked, item.since),
                        _ => (false, 0, item.since),
                    }
                })
""", 1),
    ("            if let Some(index) = oldest {\n", """            if let Some(index) = oldest {
                let dropped = self.items[index].as_ref().unwrap().packet.clone();
                let complete = self.is_complete(&dropped);
                crate::probe::lost(crate::probe::BUF, if complete { 14 } else { dropped.message_type() });
""", 1)]:
    assert s.count(old) == n, (s.count(old), old)
    s = s.replace(old, new)
open(p, "w").write(s)
