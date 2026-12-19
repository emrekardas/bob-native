// Hand-written. The parts of Rattle's std that Bob uses and Rust's std lacks. scripts/port.py
// rewrites their `std::...` paths to this module; nothing here is generated.
//
// Bob uses only part of each Rattle API here (MaybeNan<f64>, not f32), so the rest is allowed unused.
#![allow(dead_code)]
//
// Checked against github.com/anthropics/rattle, rattle/library/core/src/num.rt and
// rattle/library/core/src/num/casts.rt, and rattle/docs/REFERENCE.md ("Operators need a proof").

/// Rattle's `std::num::MaybeNan<T>`: a float whose arithmetic has no "not a NaN" proof goal. A NaN
/// that arises is carried along as IEEE 754 says. Rust's `f64` arithmetic has no such goal in the
/// first place, so this is a transparent wrapper.
///
/// One difference: Rattle's NaN "has no bits", and `to_bits` gives some NaN's bits. Here it gives
/// the bits the hardware produced (on Apple Silicon the default NaN, 0x7ff8000000000000). Both are
/// NaNs; only code that looks at a NaN's bits could tell them apart.
#[derive(Clone, Copy, Debug, PartialEq, PartialOrd)]
#[repr(transparent)]
pub struct MaybeNan<T>(T);

impl<T> MaybeNan<T> {
    /// One generic `new`, so that `MaybeNan::new(x)` takes its type from `x` as Rattle's does
    /// (Rattle's `new` is per type, and its inference picks the `f64` one).
    #[inline(always)]
    pub const fn new(value: T) -> MaybeNan<T> {
        MaybeNan(value)
    }
}

macro_rules! maybe_nan {
    ($($T:ident $Bits:ident),*) => {$(
        impl MaybeNan<$T> {
            #[inline(always)]
            pub fn to_bits(self) -> $Bits {
                self.0.to_bits()
            }

            #[inline(always)]
            pub fn is_nan(self) -> bool {
                self.0.is_nan()
            }

            #[inline(always)]
            pub fn sqrt(self) -> MaybeNan<$T> {
                MaybeNan(self.0.sqrt())
            }
        }

        maybe_nan!(@op $T, Add add, Sub sub, Mul mul, Div div, Rem rem);

        impl core::ops::Neg for MaybeNan<$T> {
            type Output = MaybeNan<$T>;
            #[inline(always)]
            fn neg(self) -> MaybeNan<$T> {
                MaybeNan(-self.0)
            }
        }
    )*};
    (@op $T:ident, $($Trait:ident $method:ident),*) => {$(
        impl core::ops::$Trait for MaybeNan<$T> {
            type Output = MaybeNan<$T>;
            #[inline(always)]
            fn $method(self, other: MaybeNan<$T>) -> MaybeNan<$T> {
                MaybeNan(core::ops::$Trait::$method(self.0, other.0))
            }
        }
    )*};
}

maybe_nan!(f32 u32, f64 u64);

pub mod casts {
    /// Rattle's `std::num::casts::FloatCast`: a float cast with no precondition. Rattle casts a
    /// float to an integer with `saturating_cast`, which rounds toward zero, stops at the ends of
    /// the range and gives 0 for a NaN (core/specs/Numbers/Int/Conversions.antt), and one float
    /// to another with `rounding_cast`, to nearest. Rust's `as` does exactly that, since 1.45.
    pub trait FloatCast<To> {
        fn cast(self) -> To;
    }

    macro_rules! float_cast {
        ($From:ident => $($To:ident),*) => {$(
            impl FloatCast<$To> for $From {
                #[inline(always)]
                fn cast(self) -> $To {
                    self as $To
                }
            }
        )*};
    }

    float_cast!(f64 => f32, f64, u8, u16, u32, u64, usize, i8, i16, i32, i64, isize);
    float_cast!(f32 => f32, f64, u8, u16, u32, u64, usize, i8, i16, i32, i64, isize);
}

pub mod panicking {
    /// Rattle's `core::panicking::abort_at`: prints `panicked: TEXT` (or `panicked at LOCATION:`
    /// and TEXT on the next line), at most 1,024 bytes, to standard error and ends the program.
    /// Rattle ends it with SIGILL (rattle REFERENCE.md, "A panic aborts"); Rust's
    /// `process::abort` raises SIGABRT. Either way the exit is abnormal and nothing unwinds.
    #[cold]
    #[inline(never)]
    pub fn abort_at(text: &str, location: &[u8]) -> ! {
        let mut msg: Vec<u8> = Vec::with_capacity(1024);
        msg.extend_from_slice(b"panicked");
        if location.is_empty() {
            msg.extend_from_slice(b": ");
        } else {
            msg.extend_from_slice(b" at ");
            msg.extend_from_slice(location);
            msg.extend_from_slice(b":\n");
        }
        msg.extend_from_slice(text.as_bytes());
        msg.push(b'\n');
        msg.truncate(1024);
        // Nothing here may panic, so a failed write is ignored, as Rattle's `report` does.
        let _ = std::io::Write::write_all(&mut std::io::stderr(), &msg);
        std::process::abort()
    }
}

pub mod thread {
    //! Rattle's `std::thread::scope`. Its scoped `join` gives the thread's value itself, since a
    //! panic aborts the whole process and no thread can end by unwinding (rattle REFERENCE.md,
    //! "A panic aborts"; library/std/src/thread.rt). Rust's `join` gives a `Result`, which with
    //! `panic = "abort"` is always `Ok`; an `Err` aborts here all the same.

    pub struct Scope<'scope, 'env: 'scope>(&'scope std::thread::Scope<'scope, 'env>);

    pub struct ScopedJoinHandle<'scope, T>(std::thread::ScopedJoinHandle<'scope, T>);

    impl<'scope, 'env> Scope<'scope, 'env> {
        #[inline]
        pub fn spawn<F, T>(&self, work: F) -> ScopedJoinHandle<'scope, T>
        where
            F: FnOnce() -> T + Send + 'scope,
            T: Send + 'scope,
        {
            ScopedJoinHandle(self.0.spawn(work))
        }
    }

    impl<'scope, T> ScopedJoinHandle<'scope, T> {
        #[inline]
        pub fn join(self) -> T {
            match self.0.join() {
                Ok(value) => value,
                Err(_) => super::panicking::abort_at("a scoped thread panicked", b""),
            }
        }
    }

    #[inline]
    pub fn scope<'env, F, T>(work: F) -> T
    where
        F: for<'scope> FnOnce(&Scope<'scope, 'env>) -> T,
    {
        std::thread::scope(|s| work(&Scope(s)))
    }
}
