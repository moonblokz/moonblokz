import sys
p=sys.argv[1]+'/tools/moonblokz-radio-simulator/src/main.rs'; s=open(p).read()
a='    // Start the GUI on the main thread (required on macOS'; assert s.count(a)==1
s=s.replace(a,'''    if let Ok(scene) = std::env::var("HEADLESS") {
        use std::time::{Duration as D, Instant as I};
        time_driver::set_simulation_speed_percent(1000);
        ui_command_tx.try_send(ui::UICommand::LoadFile(scene)).unwrap();
        let (start, mut reached, mut totals, mut kinds, mut late) = (I::now(), [0u32; 3], (0, 0, 0), [0u32; 16], 0u32);
        let (mut next, mut at_warm) = (0usize, (0, 0, 0));
        let mut spread: [Vec<u128>; 3] = Default::default();
        let mut sent_at = [I::now(); 3];
        while start.elapsed() < D::from_millis(28_000 + 3 * 12_000) {
            if next < 3 && start.elapsed() > D::from_millis(28_000 + next as u64 * 12_000) {
                if next == 0 { at_warm = totals; }
                sent_at[next] = I::now();
                ui_command_tx.try_send(ui::UICommand::StartMeasurement([1u32, 7, 42][next], 1000 + next as u32)).unwrap();
                next += 1;
            }
            match ui_refresh_rx.try_receive() {
                Ok(ui::UIRefreshState::NodeReachedInMeasurement(_, m)) => { let i = (m - 1000) as usize; reached[i] += 1; spread[i].push(sent_at[i].elapsed().as_millis() / 100); }
                Ok(ui::UIRefreshState::RadioMessagesCountUpdated(a, b, c)) => totals = (a, b, c),
                Ok(ui::UIRefreshState::NodeSentRadioMessage(_, k, _)) => kinds[k as usize & 15] += 1,
                Ok(ui::UIRefreshState::SimulationDelayWarningChanged(d)) => if d.as_millis() > 0 { late += 1 },
                Ok(_) => {}
                Err(_) => thread::sleep(D::from_millis(1)),
            }
        }
        let median: Vec<_> = spread.iter_mut().map(|v| { v.sort(); v.get(v.len() / 2).copied() }).collect();
        println!("RESULT reached {reached:?} median_s {median:?} sent/received/collided {totals:?} warm {at_warm:?} packets by type {kinds:?} late {late}");
        return;
    }

'''+a); open(p,'w').write(s)
