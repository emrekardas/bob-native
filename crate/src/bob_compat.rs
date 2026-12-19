// Hand-written. Impls on Bob's own traits that Rust's method lookup needs and Rattle's does not;
// scripts/port.py declares this module in the generated main.rs. Kept apart from rattle_compat.rs,
// which crate/mathcheck also builds without Bob's modules.

/// `span` on a `String`. Bob's `StrSpan` (at.rt) is implemented for `&str` with a `&self` receiver,
/// and Rattle finds it for a `String` receiver (lang.rt `unknown()`, from Bob 0.1.5); Rust's method
/// lookup stops one reference short. The body is at.rt's `&str` one, with its panic message.
impl crate::at::StrSpan for String {
    #[inline(always)]
    fn span(&self, lo: usize, hi: usize) -> &str {
        match self.get(lo..hi) {
            Some(x) => x,
            None => panic!("index out of range"),
        }
    }
}
