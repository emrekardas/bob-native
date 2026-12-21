// Hand-written. Rattle's portable SIMD vectors (rattle/library/core/src/simd/), which render.rt uses
// from Bob 1.0. std::simd is not in stable Rust, so these are arrays: each operation runs the same
// IEEE operation on each lane, which is what Rattle's simd_* intrinsics give, lane for lane.
// scripts/port.py rewrites `std::simd::...` to this module and declares it in main.rs.
// Adapted from Bob's tools/metal/lanes.rs (MIT, Copyright (c) 2026 Andrew).
#![allow(non_camel_case_types)]
use std::array::from_fn;
use std::ops::{Add, BitAnd, Div, Mul, Neg, Not, Sub};

pub(crate) type f64x2 = Lanes<2>;
pub(crate) type f64x4 = Lanes<4>;
pub(crate) type mask64x4 = Mask<4>;

/// Rattle's traits behind these methods; here the methods are inherent, so the names only satisfy
/// the `use` lines.
pub(crate) trait Select {}
pub(crate) trait SimdPartialOrd {}
pub(crate) trait SimdFloat {}

#[derive(Clone, Copy)]
pub(crate) struct Lanes<const N: usize>([f64; N]);

#[derive(Clone, Copy)]
pub(crate) struct Mask<const N: usize>([bool; N]);

impl<const N: usize> Lanes<N> {
    #[inline(always)]
    pub(crate) fn splat(x: f64) -> Self { Self([x; N]) }
    #[inline(always)]
    pub(crate) fn from_array(xs: [f64; N]) -> Self { Self(xs) }
    #[inline(always)]
    pub(crate) fn to_array(self) -> [f64; N] { self.0 }
    #[inline(always)]
    pub(crate) fn abs(self) -> Self { Self(self.0.map(f64::abs)) }
    #[inline(always)]
    pub(crate) fn simd_lt(self, b: Self) -> Mask<N> { Mask(from_fn(|i| self.0[i] < b.0[i])) }
    #[inline(always)]
    pub(crate) fn simd_le(self, b: Self) -> Mask<N> { Mask(from_fn(|i| self.0[i] <= b.0[i])) }
    #[inline(always)]
    pub(crate) fn simd_gt(self, b: Self) -> Mask<N> { Mask(from_fn(|i| self.0[i] > b.0[i])) }
    #[inline(always)]
    pub(crate) fn simd_ge(self, b: Self) -> Mask<N> { Mask(from_fn(|i| self.0[i] >= b.0[i])) }
}

impl<const N: usize> Mask<N> {
    #[inline(always)]
    pub(crate) fn from_bitmask(bits: u64) -> Self { Self(from_fn(|i| bits & (1 << i) != 0)) }
    #[inline(always)]
    pub(crate) fn to_bitmask(self) -> u64 {
        self.0.iter().enumerate().fold(0, |bits, (i, &v)| bits | ((v as u64) << i))
    }
    #[inline(always)]
    pub(crate) fn select(self, yes: Lanes<N>, no: Lanes<N>) -> Lanes<N> {
        Lanes(from_fn(|i| if self.0[i] { yes.0[i] } else { no.0[i] }))
    }
}

macro_rules! binary {
    ($ty:ident, $trait:ident, $method:ident, $op:tt) => {
        impl<const N: usize> $trait for $ty<N> {
            type Output = Self;
            #[inline(always)]
            fn $method(self, b: Self) -> Self { Self(from_fn(|i| self.0[i] $op b.0[i])) }
        }
    };
}
binary!(Lanes, Add, add, +);
binary!(Lanes, Sub, sub, -);
binary!(Lanes, Mul, mul, *);
binary!(Lanes, Div, div, /);
binary!(Mask, BitAnd, bitand, &);

impl<const N: usize> Neg for Lanes<N> {
    type Output = Self;
    #[inline(always)]
    fn neg(self) -> Self { Self(self.0.map(|v| -v)) }
}

impl<const N: usize> Not for Mask<N> {
    type Output = Self;
    #[inline(always)]
    fn not(self) -> Self { Self(self.0.map(|v| !v)) }
}
