//! Forward the latest raw macmon estimates into Wattch without synthesizing durations.
//! stdin carries [cpu_power, gpu_power, sample_number] from the local recorder.
//! The samples are gauges because macmon does not export a native interval duration.
use std::io::{self, BufRead};
use std::sync::{Arc, Mutex};
use std::time::Instant;
use wattch_core::{
    validate_source_set, EvidenceClass, RawValue, SamplingMode, SourceDescriptor, SourceKind,
    Temporality, Unit,
};
use wattch_daemon::{
    AcquiredReading, DaemonIdentity, PeerPolicy, SampleBackend, ServerConfig, SocketSource,
};

type Frame = (f64, f64, i64, Instant);

#[derive(Clone)]
struct Macmon {
    sources: Vec<SourceDescriptor>,
    latest: Arc<Mutex<Option<Frame>>>,
    seen: i64,
}

fn sources() -> Vec<SourceDescriptor> {
    [
        ("cpu_power", SourceKind::CpuPower, Unit::Watt),
        ("gpu_power", SourceKind::GpuPower, Unit::Watt),
        ("sample_number", SourceKind::Other, Unit::Counter),
    ]
    .into_iter()
    .enumerate()
    .map(|(i, (field, kind, unit))| SourceDescriptor {
        local_source_id: i as u32 + 1,
        source_uid: format!("local/macmon/{field}"),
        node_id: "local".into(),
        backend: "e44-macmon".into(),
        kind,
        unit,
        temporality: if i == 2 {
            Temporality::Cumulative
        } else {
            Temporality::Gauge
        },
        evidence_class: if i == 2 {
            EvidenceClass::OsTelemetry
        } else {
            EvidenceClass::ToolDerivedEstimate
        },
        source_path: format!("pipe/{field}"),
        parent_source_uid: None,
        clock_domain: "monotonic".into(),
        sampling_mode: SamplingMode::Periodic,
        nominal_period_ns: Some(100_000_000),
        max_value: None,
        resolution: None,
        labels: [(
            "semantics".into(),
            if i == 2 {
                "recorder row number"
            } else {
                "reported estimate, native duration unavailable"
            }
            .into(),
        )]
        .into(),
    })
    .collect()
}

impl SampleBackend for Macmon {
    fn descriptors(&self) -> &[SourceDescriptor] {
        &self.sources
    }

    fn begin_capture(&mut self) {
        self.seen = self.latest.lock().unwrap().map_or(0, |row| row.2);
    }

    fn sample(&mut self) -> Vec<(u32, RawValue)> {
        self.sample_acquired()
            .into_iter()
            .map(|r| (r.local_source_id, r.value))
            .collect()
    }

    fn sample_acquired(&mut self) -> Vec<AcquiredReading> {
        let Some((cpu, gpu, n, at)) = *self.latest.lock().unwrap() else {
            return vec![];
        };
        if n <= self.seen {
            return vec![];
        }
        self.seen = n;
        vec![
            AcquiredReading::new(1, RawValue::F64(cpu), at),
            AcquiredReading::new(2, RawValue::F64(gpu), at),
            AcquiredReading::new(3, RawValue::I64(n), at),
        ]
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args_os().nth(1).ok_or("missing socket path")?;
    let latest = Arc::new(Mutex::new(None));
    let backend = Macmon {
        sources: sources(),
        latest: latest.clone(),
        seen: 0,
    };
    validate_source_set(backend.descriptors())?;
    let handle = wattch_daemon::spawn(
        ServerConfig {
            socket: SocketSource::Bind(path.into()),
            identity: DaemonIdentity {
                daemon_name: "e44-macmon".into(),
                daemon_version: env!("CARGO_PKG_VERSION").into(),
                node_id: "local".into(),
            },
            peer_policy: PeerPolicy::with_grants(&[], &[]),
            limits: Default::default(),
        },
        move || Box::new(backend.clone()),
    )?;
    let mut last = 0;
    for line in io::stdin().lock().lines() {
        let at = Instant::now();
        let (cpu, gpu, n): (f64, f64, i64) = serde_json::from_str(&line?)?;
        if n != last + 1 {
            return Err("recorder discontinuity".into());
        }
        last = n;
        *latest.lock().unwrap() = Some((cpu, gpu, n, at));
    }
    handle.shutdown();
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_fresh_rows_with_original_receipt_time() {
        let at = Instant::now();
        let latest = Arc::new(Mutex::new(Some((2., 1., 1, at))));
        let mut b = Macmon {
            sources: sources(),
            latest: latest.clone(),
            seen: 0,
        };
        validate_source_set(b.descriptors()).unwrap();
        b.begin_capture();
        assert!(b.sample().is_empty());
        *latest.lock().unwrap() = Some((3., 4., 2, at));
        let rows = b.sample_acquired();
        assert_eq!(rows.len(), 3);
        assert!(rows.iter().all(|r| r.acquired_at == at));
        assert_eq!(rows[0].value, RawValue::F64(3.));
        assert_eq!(rows[1].value, RawValue::F64(4.));
        assert_eq!(rows[2].value, RawValue::I64(2));
        assert!(b.sample().is_empty());
    }
}
