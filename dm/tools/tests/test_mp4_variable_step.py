"""Metroid Prime 4: Beyond (Switch 2) frame step stubs (dm/games/040019A01E2F2001/patches.py variable_step), assembled as the rewriter places them and run natively on an
arm64 Mac against a state page. The main update's step (main+0x103e58, x8 the game's {interval, fps}) is interval / fps at target 0 or before the host has a step; with measured
intervals (+0x300 nonzero) the host's running total (+0x310) less the stub's mark (+0x318) / 30, held to 1/240 s .. 250 ms (a longer gap is 1/60 s); with the host's whole-vsync
step (+0x20) that step in its unit (+0x38, 1/60 s when 0). The step goes to +0x308 for the four other places that divide interval by fps, and to the game seconds at +0x18.
While the target is nonzero the frame routine's 120 Hz branch reads the preference flag as Performance (main+0x1042d8) and the
Graphics Mode Preference reads as Performance (1) at its six reads (PREF_READS, nothing stored), and the render-size table's 120 fps half
takes its 60 fps half (main+0xd6a240); at target 0 all run the game's own way. No game files needed; skipped where arm64 code cannot run."""
import ctypes
import importlib.util
import platform
import struct
import sys
import types
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/tools'))
from nso_asm import BL   # noqa: E402

NATIVE = sys.platform == 'darwin' and platform.machine() == 'arm64'
SIZE = 0xe20000                 # the module's text up to the last site, and room for the stubs
STUBS = 0xe00000
RET = 0xd65f03c0
STEP, FLAG, TABLE = 0x103e58, 0x1042d8, 0xd6a240
PREF_READS = {0x99ab14: 9, 0x99ab3c: 11, 0x79cfc4: 9, 0x84ffa4: 8, 0x99aca0: 0, 0x79d104: 8}   # site: the register the preference is loaded into
READERS = (0x2dd750, 0x2e758c, 0x87defc, 0xb60ab4)


def f32(x): return struct.unpack('<I', struct.pack('<f', x))[0]


def load_patches():
    spec = importlib.util.spec_from_file_location('mp4_patches', REPO / 'dm/games/040019A01E2F2001/patches.py')
    assert spec is not None and spec.loader is not None
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


@unittest.skipUnless(NATIVE, 'runs arm64 code natively: an arm64 Mac only')
class Mp4VariableStep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        libc = cls.libc = ctypes.CDLL(None)
        libc.mmap.restype = ctypes.c_void_p
        libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
        cls.code = libc.mmap(None, SIZE, 7, 0x1002 | 0x800, -1, 0)
        cls.page = libc.mmap(None, 0x4000, 3, 0x1002, -1, 0)
        assert cls.code not in (None, ctypes.c_void_p(-1).value) and cls.page not in (None, ctypes.c_void_p(-1).value)
        image = bytearray(SIZE); pos = [STUBS]; puts = {}

        def emit(w): struct.pack_into('<I', image, pos[0], w); pos[0] += 4
        ctx = types.SimpleNamespace(here=lambda: pos[0], emit=emit, site=lambda off, orig: None, put=lambda off, words, why: puts.__setitem__(off, words),
                                    state=cls.page - cls.code, capabilities=set())
        load_patches().variable_step(ctx)
        cls.ctx = ctx
        assert sorted(puts) == sorted((STEP, FLAG, TABLE) + READERS + tuple(PREF_READS)), sorted(puts)

        def target(at): return at + (((puts[at][0] & 0x3ffffff) ^ 0x2000000) - 0x2000000) * 4
        for back in (0x103e68, FLAG + 4, TABLE + 4) + tuple(a + 4 for a in PREF_READS) + tuple(r + 4 for r in READERS):
            struct.pack_into('<I', image, back, RET)   # where each stub comes back: a ret to the trampoline
        # trampolines: stp x29,x30,[sp,#-16]!; <set up>; bl stub; <result>; ldp x29,x30,[sp],#16; ret
        t = cls.tramp = {}
        at = STUBS + 0x10000
        def tramp(name, pre, stub, post):
            nonlocal at
            t[name] = at; words = [0xa9bf7bfd] + pre
            words.append(BL(at + 4 * len(words), stub)); words += post + [0xa8c17bfd, RET]
            struct.pack_into(f'<{len(words)}I', image, at, *words); at += 4 * len(words)
        tramp('step', [0xaa0003e8], target(STEP), [])                    # mov x8,x0: the game's {interval, fps}; s0 the step
        tramp('flag', [0xd1131408], target(FLAG), [0x2a0803e0])       # sub x8,x0,#0x4c5: x0 the flag's address; w0 = w8, the flag the branch uses
        for a, n in PREF_READS.items():   # x8, x9 = the preference's address; w0 = the register it was read into (0x79d104: w8 | the getter's w0 << 8, w0 set to 7 first)
            tramp(a, [0xaa0003e8, 0xaa0003e9] + ([0x528000e0] if a == 0x79d104 else []), target(a), [0x2a002100] if a == 0x79d104 else [0x2a0003e0 | n << 16])
        tramp('table', [0xaa0003e8, 0xd2800009], target(TABLE), [])   # mov x8,x0: the table; x9 = 0, the value its last store writes
        for r in READERS[1:]:
            tramp(r, [], target(r), [])                                   # fdiv s0,s0,s1 (s0 interval, s1 fps as floats)
        libc.pthread_jit_write_protect_np(0)
        ctypes.memmove(cls.code, bytes(image), SIZE)
        libc.pthread_jit_write_protect_np(1)
        libc.sys_icache_invalidate(ctypes.c_void_p(cls.code), ctypes.c_size_t(SIZE))
        cls.fs = (ctypes.c_uint32 * 2)(1, 60)
        cls.c_step = ctypes.CFUNCTYPE(ctypes.c_float, ctypes.c_void_p)(cls.code + t['step'])
        cls.c_flag = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)(cls.code + t['flag'])
        cls.c_pref = {a: ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)(cls.code + t[a]) for a in PREF_READS}
        cls.c_table = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(cls.code + t['table'])
        cls.c_read = {r: ctypes.CFUNCTYPE(ctypes.c_float, ctypes.c_float, ctypes.c_float)(cls.code + t[r]) for r in READERS[1:]}

    def u32(self, off, value=None):
        p = ctypes.c_uint32.from_address(self.page + off)
        if value is not None: p.value = value
        return p.value

    def f64(self, off, value=None):
        p = ctypes.c_double.from_address(self.page + off)
        if value is not None: p.value = value
        return p.value

    def step(self, interval=1, fps=60):
        self.fs[0], self.fs[1] = interval, fps
        return self.c_step(ctypes.addressof(self.fs))

    def setUp(self):
        self.u32(0, f32(120.0)); self.u32(0x20, 0); self.u32(0x38, 0); self.u32(0x300, 0); self.u32(0x308, 0)
        self.f64(0x310, 0.0); self.f64(0x318, 0.0); self.f64(0x18, 0.0)

    def present(self, units):   # the host's present in variable mode (30 Hz units)
        self.u32(0x300, f32(units)); self.f64(0x310, self.f64(0x310) + units)

    def test_declares_variable(self):
        self.assertIn('FRAME_STEP_VARIABLE', self.ctx.capabilities)

    def test_target_0_is_the_games_own(self):
        self.u32(0, 0); self.present(0.3); self.u32(0x20, 2)
        for iv, fps in ((1, 60), (2, 120), (1, 120)):
            self.assertAlmostEqual(self.step(iv, fps), iv / fps, places=7)
        self.assertEqual(self.u32(0x308), 0)
        self.assertEqual(self.f64(0x18), 0.0)
        for r, c in self.c_read.items():
            self.assertAlmostEqual(c(1.0, 60.0), 1 / 60, places=7, msg=hex(r))
        for v in (0, 1):
            self.assertEqual(self.flag(v), v, 'the flag')

    def test_measured_intervals(self):
        total = 0.0
        for units in (0.25, 0.3, 0.4, 0.5, 1.0, 0.27):   # 120, 100, 75, 60, 30, 111 fps
            self.present(units); total += units / 30
            got = self.step(2, 120)
            self.assertAlmostEqual(got, units / 30, places=6)
            for r, c in self.c_read.items():
                self.assertEqual(c(2.0, 120.0), got, hex(r))
        self.assertAlmostEqual(self.f64(0x18), total, places=6, msg='game seconds')

    def test_held_to_1_240_s_and_long_gap(self):
        self.present(0.5); self.step()
        self.assertAlmostEqual(self.step(), 1 / 240, places=7)
        self.present(20.0)
        self.assertAlmostEqual(self.step(), 1 / 60, places=7)
        self.assertEqual(self.f64(0x318), self.f64(0x310))

    def test_whole_vsync_step(self):
        self.u32(0x20, 2)
        self.assertAlmostEqual(self.step(), 2 / 60, places=7)
        self.u32(0x38, 120); self.u32(0x20, 3)
        self.assertAlmostEqual(self.step(), 3 / 120, places=7)
        self.u32(0x20, 0)
        self.assertAlmostEqual(self.step(2, 120), 1 / 60, places=7, msg='no step yet: the game\'s own')
        self.assertEqual(self.u32(0x308), 0, 'and the readers take the game\'s own too')

    def flag(self, v):
        r = (ctypes.c_uint8 * 1)(v)
        return self.c_flag(ctypes.addressof(r))

    def test_flag_is_performance_while_the_host_sets_the_rate(self):
        for v in (0, 1):
            self.assertEqual(self.flag(v), 1)

    def pref(self, a, value):
        g = (ctypes.c_uint32 * 1)(value)
        r = self.c_pref[a](ctypes.addressof(g))
        self.assertEqual(g[0], value, 'nothing stored')
        return r

    def test_preference_reads_as_performance_while_the_host_sets_the_rate(self):
        for a in PREF_READS:
            for v in (0, 1, 2):
                self.assertEqual(self.pref(a, v), 0x101 if a == 0x79d104 else 1, hex(a))
        self.u32(0, 0)
        for a in PREF_READS:
            for v in (0, 1, 2):
                self.assertEqual(self.pref(a, v), 0x700 | v if a == 0x79d104 else v, "target 0: the player's choice, " + hex(a))


    def table(self):
        tb = (ctypes.c_uint64 * 8)(*range(1, 9))   # {output, render} entries 0..3: 1..8
        self.c_table(ctypes.addressof(tb))
        return list(tb)

    def test_table_120_half_takes_the_60_half(self):
        self.assertEqual(self.table(), [1, 2, 3, 4, 1, 2, 3, 4])
        self.u32(0, 0)
        self.assertEqual(self.table(), [1, 2, 3, 4, 0, 0, 7, 8], "target 0: the game's own (its last store: entry 2 zero)")


if __name__ == '__main__':
    unittest.main()
