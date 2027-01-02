//! The radio's part of the chain configuration (configuration specification
//! §10.2): the runtime builds the radio's set from the identifiers 11 to 19 and
//! publishes it at each change.

use moonblokz_configuration::{ActiveConfig, ConfigChangeSink};
use moonblokz_radio_lib::{RadioConfiguration, RadioConfigurationWatch, ScoringMatrix};

/// Publishes the radio's parameters whenever the configuration changes them.
pub struct RadioParameters {
    watch: &'static RadioConfigurationWatch,
}

impl RadioParameters {
    /// Puts the defaults of the registry into `watch`. The board makes this
    /// before it starts the radio, which needs a set.
    pub fn new(watch: &'static RadioConfigurationWatch) -> Self {
        let parameters = Self { watch };
        parameters.on_configuration_changed(&ActiveConfig::defaults());
        parameters
    }
}

impl ConfigChangeSink for RadioParameters {
    /// Called inside a blockchain call, so it only publishes and never waits.
    fn on_configuration_changed(&self, config: &ActiveConfig<'_>) {
        let new = RadioConfiguration {
            delay_between_tx_packets: config.delay_between_tx_packets(),
            delay_between_tx_messages: config.delay_between_tx_messages(),
            echo_request_minimal_interval: config.echo_request_minimal_interval(),
            echo_messages_target_interval: config.echo_messages_target_interval(),
            echo_gathering_timeout: config.echo_gathering_timeout(),
            relay_position_delay: config.relay_position_delay(),
            scoring_matrix: ScoringMatrix::new_from_encoded(&config.scoring_matrix()),
            retry_interval_for_missing_packets: config.retry_interval_for_missing_packets(),
            tx_maximum_random_delay: config.tx_maximum_random_delay(),
        };
        if self.watch.try_get().as_ref() != Some(&new) {
            log::info!("radio: new parameters");
            self.watch.sender().send(new);
        }
    }
}
