// Hand-written. See Cargo.toml. The two modules are Bob's own files, unchanged.
#[path = "../../src/rattle_compat.rs"]
#[allow(dead_code)]
mod rattle_compat;
#[path = "../../src/rattle_math/mod.rs"]
mod rattle_math;

use std::io::{BufRead, Write};

fn main() {
    let stdin = std::io::stdin();
    let mut out = std::io::BufWriter::new(std::io::stdout());
    for line in stdin.lock().lines() {
        let line = line.expect("stdin");
        let w: Vec<&str> = line.split_whitespace().collect();
        if w.is_empty() {
            continue;
        }
        let f = |i: usize| f64::from_bits(u64::from_str_radix(w[i], 16).expect("hex"));
        let r = match w[0] {
            "sin" => rattle_math::f64_sin(f(1)),
            "cos" => rattle_math::f64_cos(f(1)),
            "tan" => rattle_math::f64_tan(f(1)),
            "asin" => rattle_math::f64_asin(f(1)),
            "acos" => rattle_math::f64_acos(f(1)),
            "atan" => rattle_math::f64_atan(f(1)),
            "atan2" => rattle_math::f64_atan2(f(1), f(2)),
            "exp" => rattle_math::f64_exp(f(1)),
            "ln" => rattle_math::f64_ln(f(1)),
            "powf" => rattle_math::f64_powf(f(1), f(2)),
            "powi" => rattle_math::f64_powi(f(1), w[2].parse::<i32>().expect("int")),
            // The platform's libm, for comparison only.
            "libm_sin" => f(1).sin(),
            "libm_cos" => f(1).cos(),
            other => panic!("unknown function {other}"),
        };
        writeln!(out, "{:016x}", r.to_bits()).expect("stdout");
    }
}
