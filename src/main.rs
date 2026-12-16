use std::{
    env,
    io::{self, BufRead, Write},
    time::Instant,
};
use wgpu::*;

const NX: u32 = 2560;
const NY: u32 = 1440;
const N: u32 = 2_000_000;
const WARM: i32 = 180;
const RATE: i32 = 30;
const END: i32 = 40 * RATE;
const SEED: u32 = 0x51edb10d;

fn main() {
    let args: Vec<String> = env::args().collect();
    let opt = |s: &str, default: u32| -> u32 {
        args.iter()
            .position(|a| a == s)
            .map(|i| args[i + 1].parse::<u32>().unwrap())
            .unwrap_or(default)
    };
    let live = args.iter().any(|a| a == "--live");
    let w = opt("--width", if live { 960 } else { 1920 });
    assert!(w % 16 == 0 && w <= 2560);
    let h = w * 9 / 16;
    let start = opt("--start", 0) as i32;
    let end = (opt("--end", END as u32) as i32).min(END);
    let stride = opt("--stride", 1).max(1) as i32;
    let seed = opt("--seed", SEED);
    let study = opt("--study", 0);
    let bench = args.iter().any(|a| a == "--bench");
    let inst = Instance::new(InstanceDescriptor::new_without_display_handle());
    let mut adapters = pollster::block_on(inst.enumerate_adapters(Backends::VULKAN));
    adapters.sort_by_key(|a| match a.get_info().device_type {
        DeviceType::DiscreteGpu => 0,
        DeviceType::IntegratedGpu => 1,
        _ => 2,
    });
    let gpu = opt("--gpu", 0) as usize;
    let Some(a) = adapters.get(gpu) else {
        eprintln!(
            "Vulkan adapter {gpu} unavailable ({} found). Check your Vulkan driver or --gpu index.",
            adapters.len()
        );
        std::process::exit(2);
    };
    let info = a.get_info();
    eprintln!("{info:?}");
    eprintln!("agents {N} field {NX}x{NY} warm {WARM} seed {seed} fps {RATE} frames [{start},{end}) step {stride} res {w}x{h} study {study}");
    let (dev, q) = pollster::block_on(a.request_device(&DeviceDescriptor::default())).unwrap();
    let uniform = BufferUsages::UNIFORM | BufferUsages::COPY_DST;
    let ram = BufferUsages::MAP_READ | BufferUsages::COPY_DST;
    let storage = BufferUsages::STORAGE | BufferUsages::COPY_DST | BufferUsages::COPY_SRC;
    let buf = |size: u32, usage: BufferUsages| {
        dev.create_buffer(&BufferDescriptor {
            label: None,
            size: size as u64,
            usage,
            mapped_at_creation: false,
        })
    };
    let cells = NX * NY;
    let frame = w * h * 4;
    let p = buf(64, uniform);
    let agents = buf(N * 32, storage);
    let ab = [buf(cells * 32, storage), buf(cells * 32, storage)];
    let envmap = buf(cells * 16, storage);
    let tally = buf(cells * 4, storage);
    let glints = buf(w * h * 8, storage);
    let rgba = buf(frame, storage);
    let lace = buf(cells * 16, storage);
    let read = buf(frame, ram);
    let audit = args.iter().any(|a| a == "--audit");
    let trace = if audit { Some(buf(N * 32, ram)) } else { None };
    // Observe an existing agent without feeding any data back to the solver.
    // With a point, read the full array just once, then 32 bytes per captured step.
    let pick_x = opt("--pick-x", u32::MAX);
    let pick_y = opt("--pick-y", u32::MAX);
    let mut picked = opt("--track-id", u32::MAX);
    let tracking = picked < N || (pick_x < NX && pick_y < NY);
    let probe = tracking.then(|| buf(if picked < N { 32 } else { N * 32 }, ram));
    let shader = dev.create_shader_module(ShaderModuleDescriptor {
        label: Some("Retina"),
        source: ShaderSource::Wgsl(include_str!("colony.wgsl").into()),
    });
    let entries: Vec<_> = (0..9)
        .map(|i| BindGroupLayoutEntry {
            binding: i,
            visibility: ShaderStages::COMPUTE,
            ty: BindingType::Buffer {
                ty: if i == 0 {
                    BufferBindingType::Uniform
                } else {
                    BufferBindingType::Storage { read_only: i == 2 }
                },
                has_dynamic_offset: false,
                min_binding_size: None,
            },
            count: None,
        })
        .collect();
    let bgl = dev.create_bind_group_layout(&BindGroupLayoutDescriptor {
        label: None,
        entries: &entries,
    });
    let layout = dev.create_pipeline_layout(&PipelineLayoutDescriptor {
        label: None,
        bind_group_layouts: &[Some(&bgl)],
        immediate_size: 0,
    });
    let pipeline = |s: &str| {
        dev.create_compute_pipeline(&ComputePipelineDescriptor {
            label: Some(s),
            layout: Some(&layout),
            module: &shader,
            entry_point: Some(s),
            compilation_options: Default::default(),
            cache: None,
        })
    };
    let prep = pipeline("prepare");
    let spawn = pipeline("seed_cells");
    let sense = pipeline("walk");
    let grow = pipeline("matrix");
    let head = pipeline("bodies");
    let lens = pipeline("photograph");
    let groups = [0, 1].map(|i| {
        let v = [
            &p,
            &agents,
            &ab[i],
            &ab[1 - i],
            &envmap,
            &tally,
            &glints,
            &rgba,
            &lace,
        ];
        let bindings: Vec<_> = v
            .iter()
            .enumerate()
            .map(|(j, b)| BindGroupEntry {
                binding: j as u32,
                resource: b.as_entire_binding(),
            })
            .collect();
        dev.create_bind_group(&BindGroupDescriptor {
            label: None,
            layout: &bgl,
            entries: &bindings,
        })
    });
    let mut phase: usize = 0;
    let mut out = io::BufWriter::with_capacity(frame as usize, io::stdout().lock());
    let mut input = io::stdin().lock().lines();
    let mut index = -WARM;
    let mut init = true;
    let mut after_reset = false;
    let mut written = 0;
    let mut clock = Instant::now();
    let all = clock;
    while index < end || live {
        let mut interact = [0f32; 8]; // cursor xy, dose, radius; camera center xy, width, shock
        let mut freeze = false;
        if index == 0 && after_reset {
            // The reset request itself owns the first post-warmup frame.
            after_reset = false;
        } else if index >= 0 && live {
            let Some(Ok(line)) = input.next() else {
                break;
            };
            let v: Vec<f32> = line
                .split_whitespace()
                .filter_map(|s| s.parse().ok())
                .collect();
            if v.len() < 10 {
                break;
            }
            interact.copy_from_slice(&v[0..8]);
            freeze = v[8] > 0.0;
            if v[9] > 0.0 {
                after_reset = true;
                init = true;
                phase = 0;
                index = -WARM;
                freeze = false;
                interact = [0f32; 8];
            }
        }
        let capture = index >= 0 && (live || (index >= start && (index - start) % stride == 0));
        let shown = index - i32::from(freeze);
        let data = [
            (shown + WARM) as u32,
            seed,
            w,
            h,
            (shown as f32 / RATE as f32).to_bits(),
            study,
            0,
            0,
        ];
        let mut bytes = Vec::with_capacity(64);
        for x in data
            .iter()
            .copied()
            .chain(interact.into_iter().map(f32::to_bits))
        {
            bytes.extend_from_slice(&x.to_le_bytes());
        }
        q.write_buffer(&p, 0, &bytes);
        let mut enc = dev.create_command_encoder(&Default::default());
        if capture {
            enc.clear_buffer(&glints, 0, None);
        }
        if init {
            enc.clear_buffer(&tally, 0, None);
        }
        {
            let mut pass = enc.begin_compute_pass(&Default::default());
            let mut run = |k: &ComputePipeline, i: usize, x: u32, y: u32| {
                pass.set_pipeline(k);
                pass.set_bind_group(0, &groups[i], &[]);
                pass.dispatch_workgroups(x, y, 1);
            };
            if init {
                run(&prep, 1, NX / 16, NY / 16);
                run(&spawn, 0, N.div_ceil(256), 1);
                init = false;
            }
            if !freeze {
                run(&sense, phase, N.div_ceil(256), 1);
                run(&grow, phase, NX / 16, NY / 16);
                phase = 1 - phase;
            }
            if capture {
                run(&head, phase, N.div_ceil(256), 1);
                run(&lens, phase, w.div_ceil(16), h.div_ceil(16));
            }
        }
        if capture {
            enc.copy_buffer_to_buffer(&rgba, 0, &read, 0, frame as u64);
        }
        let checkpoint =
            trace.is_some() && !freeze && [0, 450, 570, 900, 1140, 1199].contains(&index);
        if checkpoint {
            enc.copy_buffer_to_buffer(&agents, 0, trace.as_ref().unwrap(), 0, (N * 32) as u64);
        }
        let observe = capture && tracking;
        let (offset, length) = if picked < N {
            (picked as u64 * 32, 32u64)
        } else {
            (0, N as u64 * 32)
        };
        if observe {
            enc.copy_buffer_to_buffer(&agents, offset, probe.as_ref().unwrap(), 0, length);
        }
        q.submit([enc.finish()]);
        if observe {
            let buf = probe.as_ref().unwrap();
            let slice = buf.slice(..length);
            slice.map_async(MapMode::Read, |v| v.unwrap());
            dev.poll(PollType::wait_indefinitely()).unwrap();
            {
                let data = slice.get_mapped_range().unwrap();
                let fetch = |pos: usize| f32::from_le_bytes(data[pos..pos + 4].try_into().unwrap());
                if picked >= N {
                    let mut best = f32::INFINITY;
                    for id in 0..N {
                        if ((id >> 12) & 255) < 65 {
                            continue;
                        }
                        let i = id as usize * 32;
                        let d = (fetch(i) - pick_x as f32).powi(2)
                            + (fetch(i + 4) - pick_y as f32).powi(2);
                        if d < best {
                            picked = id;
                            best = d;
                        }
                    }
                }
                let begin = if length == 32 {
                    0
                } else {
                    picked as usize * 32
                };
                let v: [f32; 8] = std::array::from_fn(|i| fetch(begin + 4 * i));
                eprintln!(
                    "cell,{index},{picked},{},{},{},{},{},{},{},{}",
                    v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7]
                );
            }
            buf.unmap();
        }
        if checkpoint {
            let buf = trace.as_ref().unwrap();
            buf.slice(..).map_async(MapMode::Read, |v| v.unwrap());
            dev.poll(PollType::wait_indefinitely()).unwrap();
            {
                let memory = buf.slice(..).get_mapped_range().unwrap();
                let (mut sum, mut hash, mut moving, mut patch) =
                    (0.0f64, 14695981039346656037u64, 0, 0);
                for bytes in memory.chunks_exact(32) {
                    let get =
                        |i: usize| f32::from_le_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
                    let (x, y, vx, vy, e) = (get(0), get(1), get(2), get(3), get(4));
                    assert!(
                        (0.0..NX as f32).contains(&x)
                            && (0.0..NY as f32).contains(&y)
                            && (0.0..=1.0).contains(&e)
                    );
                    if vx * vx + vy * vy > 0.000001 {
                        moving += 1;
                    }
                    if (x - 1296.0).hypot(y - 680.0) < 340.0 {
                        patch += 1;
                    }
                    sum += e as f64;
                    for word in bytes.chunks_exact(8) {
                        hash = (hash ^ u64::from_le_bytes(word.try_into().unwrap()))
                            .wrapping_mul(1099511628211);
                    }
                }
                eprintln!("state frame={index} moving={moving} central_r340={patch} mean_energy={:.6} hash64={hash:016x}",sum/N as f64);
            }
            buf.unmap();
        }
        if capture {
            read.slice(..).map_async(MapMode::Read, |v| v.unwrap());
            dev.poll(PollType::wait_indefinitely()).unwrap();
            if !bench {
                let bytes = read.slice(..).get_mapped_range().unwrap();
                if out.write_all(&bytes).and_then(|_| out.flush()).is_err() {
                    break;
                }
            }
            read.unmap();
            written += 1;
        } else if index % 32 == 0 {
            dev.poll(PollType::wait_indefinitely()).unwrap();
        }
        if !freeze && index % 120 == 0 {
            eprintln!(
                "at {index}: {:.2}s/interval  {:.2}s since launch",
                clock.elapsed().as_secs_f32(),
                all.elapsed().as_secs_f32()
            );
            clock = Instant::now();
        }
        if !freeze {
            index += 1;
        }
    }
    eprintln!(
        "output {written} frames, {:.3}s total",
        all.elapsed().as_secs_f32()
    );
}
