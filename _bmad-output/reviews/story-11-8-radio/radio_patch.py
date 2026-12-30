# Throwaway: links the radio (A), and with `B` also the blockchain's entry points, into a COPY.
import sys
d,mode=sys.argv[1:]; assert '/scratchpad/' in d
p=d+'/firmware/moonblokz-node-rp2040/src/main.rs'; s=open(p).read()
def r(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
task='''
#[allow(clippy::too_many_arguments)]
#[embassy_executor::task]
async fn radio_task(
    spawner: Spawner,
    nss: Peri<'static, AnyPin>, reset: Peri<'static, AnyPin>, dio1: Peri<'static, AnyPin>,
    busy: Peri<'static, AnyPin>, tx_en: Peri<'static, AnyPin>,
    spi: Peri<'static, embassy_rp::peripherals::SPI1>,
    clk: Peri<'static, embassy_rp::peripherals::PIN_14>,
    mosi: Peri<'static, embassy_rp::peripherals::PIN_15>,
    miso: Peri<'static, embassy_rp::peripherals::PIN_24>,
    tx: Peri<'static, embassy_rp::dma::AnyChannel>, rx: Peri<'static, embassy_rp::dma::AnyChannel>,
) {
    use lora_phy::mod_params::{Bandwidth, CodingRate, SpreadingFactor};
    use moonblokz_radio_lib::*;
    let mut device = radio_devices::rp_lora_sx1262::RadioDevice::new();
    if device.initialize(nss, reset, dio1, busy, Some(tx_en), spi, clk, mosi, miso, tx, rx, None,
        900_000_000, SpreadingFactor::_7, Bandwidth::_125KHz, CodingRate::_4_5).await.is_err() {
        log::error!("radio");
    }
    let mut m = RadioCommunicationManager::new();
    let config = RadioConfiguration {
        delay_between_tx_packets: 200, delay_between_tx_messages: 5, echo_request_minimal_interval: 1,
        echo_messages_target_interval: 100, echo_gathering_timeout: 1, relay_position_delay: 5,
        scoring_matrix: ScoringMatrix::new_from_encoded(&SCORING_MATRIX_DEFAULT),
        retry_interval_for_missing_packets: 60, tx_maximum_random_delay: 200,
    };
    if m.initialize(config, &spawner, device, 1, 1).is_err() { log::error!("radio"); }
    loop {
        if let Ok(IncomingMessageItem::NewMessage(msg)) = m.receive_message().await {
            let body = msg.payload();
            let out = match msg.message_type() {
                0 => RadioMessage::add_block_with(1, 2, body),
                1 => RadioMessage::add_transaction_with(1, 2, 3, body),
                2 => RadioMessage::get_mempool_state_with(1),
                _ => RadioMessage::request_full_block_with(1, 2),
            };
            let _ = m.send_message(out);
            let _ = m.report_message_processing_status(MessageProcessingResult::NewBlockAdded(msg));
            PROBE
        }
    }
}

#[embassy_executor::main]
'''.replace('PROBE','LOCAL_COMMANDS.send(LocalCommand::Probe(GENESIS_CHAIN_CONFIG)).await;' if mode=='B' else '')
r('\n#[embassy_executor::main]\n',task)
r('use embassy_rp::gpio::{Level, Output};','use embassy_rp::gpio::{AnyPin, Level, Output};')
r('    let usb = peripherals.USB;\n','''    let usb = peripherals.USB;
    let (p13, p23, p16, p18, p17) = (peripherals.PIN_13, peripherals.PIN_23, peripherals.PIN_16, peripherals.PIN_18, peripherals.PIN_17);
    let (spi, p14, p15, p24) = (peripherals.SPI1, peripherals.PIN_14, peripherals.PIN_15, peripherals.PIN_24);
    let (d0, d1) = (peripherals.DMA_CH0, peripherals.DMA_CH1);
''')
r('                spawner.spawn(heartbeat(&CORE1_ALIVE)).unwrap();\n','''                spawner.spawn(heartbeat(&CORE1_ALIVE)).unwrap();
                spawner.spawn(radio_task(spawner, p13.into(), p23.into(), p16.into(), p18.into(), p17.into(), spi, p14, p15, p24, d0.into(), d1.into())).unwrap();
''')
open(p,'w').write(s)
if mode=='B':
    p=d+'/crates/moonblokz-node-runtime/src/lib.rs'; s=open(p).read()
    r('pub enum LocalCommand {\n','pub enum LocalCommand {\n    /// Throwaway.\n    Probe(&\'static [u8]),\n')
    r('            Either::First(()) => next = tick(bc),\n','            Either::First(()) => next = tick(bc),\n            Either::Second(LocalCommand::Probe(b)) => next = probe(bc, b),\n')
    i=s.index('/// `on_tick` at the deadline; returns the next one.\n'); j=s.index(') -> NextCall {\n',i)
    head=s[i:j].replace('/// `on_tick` at the deadline; returns the next one.\n','').replace('fn tick<','fn probe<').replace('    >,\n','    >,\n    b: &[u8],\n')
    qhead=head.replace('fn probe<','fn queries<').replace('bc: &mut Blockchain<','bc: &Blockchain<')
    qbody=''') {
    use core::hint::black_box as k;
    use moonblokz_chain_types::TransactionView;
    if let Some(t) = TransactionView::from_bytes(b) { k(&bc.query_transaction_state(&t)); }
    k(&bc.query_balance(k(3)));
    let _ = bc.query_address_utxos(&[k(1); PUBLIC_KEY_SIZE], |u| { k(&u); });
    let mut buf = [0u8; MAX_BLOCK_SIZE];
    if let Ok(v) = bc.query_block_by_hash(&[k(1); 32], &mut buf) { k(v.sequence()); }
    if let Ok(v) = bc.query_block_by_sequence(k(1), &mut buf) { k(v.sequence()); }
    if let Some(t) = bc.mempool_transaction(&[k(1); 32]) { k(t.len()); }
}

'''
    body=''') -> NextCall {
    use core::hint::black_box as k;
    use moonblokz_chain_types::{BlockView, TransactionView};
    let now = now_ms();
    if let Ok(v) = BlockView::from_bytes(b) { k(&bc.receive_block(v, now)); }
    if let Some(t) = TransactionView::from_bytes(b) { k(&bc.receive_transaction(t, now)); }
    if let Some(t) = TransactionView::from_bytes(b) { k(&bc.submit_local_transaction(t, now)); }
    if let Some(m) = moonblokz_blockchain::SupportView::from_bytes(b) { k(&bc.receive_support(m, now)); }
    queries(bc, b);
    k(&bc.receive_replenishment_request(k(3), &[k(1), k(2)], now));
    tick(bc)
}

'''
    s=s[:i]+head+body+qhead+qbody+s[i:]
    open(p,'w').write(s)
