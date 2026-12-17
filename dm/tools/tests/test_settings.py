"""Offer the resolution control only when the rewritten build supports it, and the game's upscaler choice only to games whose shader map holds their own upscaler (an NDSR pack's network: game.py upscaler_keys)."""
from pathlib import Path
import sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'games'))
import settings

class ResolutionSetting(unittest.TestCase):
    def test_verified_rewrite_required(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(settings.nacp,'languages',return_value=['en-US']):
            p=Path(tmp)/'main.fixups.tsv'
            for header,supported in [('# BUILD_ID\t3c10ec35c5ef4c3686b4053afb0e58e7\n',False),
                                     ('# DYNAMIC_RESOLUTION\t1\n',True),('',False)]:
                p.write_text(header)
                rows=settings.build('010056B015FE8000',tmp,'unused')['settings']
                dr=[s for s in rows if s['env']=='DM_DYNAMIC_RESOLUTION']
                self.assertEqual(bool(dr),supported)
                if dr:self.assertEqual((dr[0]['kind'],dr[0]['default']),('toggle','0'))
                fps=next(s for s in rows if s['env']=='DM_FPS_TARGET')
                self.assertEqual(fps['default'],'60')
                self.assertEqual(fps['options'],[['30','30 fps'],['60','60 fps']])

class FrameRateOption(unittest.TestCase):
    def test_variable_rate_requires_verified_clocks(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings.nacp, 'languages', return_value=['en-US']):
            table = Path(tmp) / 'main.fixups.tsv'
            for variable in (False, True):
                table.write_text('# FRAME_STEP_VARIABLE\t1\n' if variable else '')
                rows = {s['env']: s for s in settings.build('01007EF00011E000', tmp, 'unused')['settings']}
                self.assertEqual('DM_VARIABLE_STEP' in rows, variable)
                if variable:
                    self.assertEqual(rows['DM_VARIABLE_STEP']['default'], '0')
                self.assertEqual(rows['DM_FPS_TARGET']['options'], [['30', '30 fps'], ['60', '60 fps']])

    def test_120_for_a_game_checked_at_that_speed_on_either_platform(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(settings.nacp,'languages',return_value=['en-US']):
            (Path(tmp)/'main.fixups.tsv').write_text('')
            for gid,platform,has in [('04007EF01F8AE000','mac',True),('04007EF01F8AE000','ios',True),('0100A1C00359C000','mac',True),('0100A1C00359C000','ios',True),('010056B015FE8000','mac',False),('010056B015FE8000','ios',False)]:   # Fortune's Weave (fps_max 120, a limiter the host writes), TowerFall (fps_max 120, no limiter: its present interval alone), NieR:Automata (none)
                with patch.dict(settings.os.environ,{'SETTINGS_PLATFORM':platform}):
                    fps=next(s for s in settings.build(gid,tmp,'unused')['settings'] if s['env']=='DM_FPS_TARGET')
                self.assertEqual(fps['default'],'60',gid)
                self.assertEqual(fps['options'],[['30','30 fps'],['60','60 fps']]+([['120','120 fps']] if has else []),(gid,platform))

    def test_40_only_where_the_frame_step_takes_ticks_of_1_120_s(self):
        """40 fps needs a frame step stub in ticks of 1/120 s (FRAME_STEP_120 in main's fixups table: Ocarina of Time's ratio stub); both platforms offer it, the host and iOS launcher check the screen"""
        with tempfile.TemporaryDirectory() as tmp,patch.object(settings.nacp,'languages',return_value=['en-US']):
            p=Path(tmp)/'main.fixups.tsv'
            for header,platform,has in [('# FRAME_STEP_120\t1\n','ios',True),('# FRAME_STEP_120\t1\n','mac',True),('','ios',False),('# DYNAMIC_RESOLUTION\t1\n','mac',False)]:
                p.write_text(header)
                with patch.dict(settings.os.environ,{'SETTINGS_PLATFORM':platform}):
                    fps=next(s for s in settings.build('0400486024DEC000',tmp,'unused')['settings'] if s['env']=='DM_FPS_TARGET')
                self.assertEqual(fps['default'],'60',(header,platform))
                self.assertEqual(fps['options'],[['30','30 fps']]+([['40','40 fps']] if has else [])+[['60','60 fps'],['120','120 fps']],(header,platform))   # Ocarina: fps_max 120

    def test_sword_and_shield_offer_30_and_60_fps(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings.nacp, 'languages', return_value=['en-US']):
            (Path(tmp) / 'main.fixups.tsv').write_text('# FPS_CUT_MODE\t0xc000\n')
            for gid in ('0100ABF008968000', '01008DB008C2C000'):
                for platform in ('ios', 'mac'):
                    with patch.dict(settings.os.environ, {'SETTINGS_PLATFORM': platform, 'GFXAPI': 'nvn'}):
                        rows = {s['env']: s for s in settings.build(gid, tmp, 'unused')['settings']}
                    self.assertEqual(rows['DM_FPS_TARGET']['default'], '60', (gid, platform))
                    self.assertEqual(rows['DM_FPS_TARGET']['options'], [['30', '30 fps'], ['60', '60 fps']], (gid, platform))
                    self.assertEqual(rows['DM_FRAMEGEN']['needs'], 'DM_FPS_TARGET=30', (gid, platform))

    def test_game_own_frame_rate_where_the_profile_has_no_target(self):
        """A game whose frame step stub can step by measured time (FRAME_STEP_VARIABLE) and whose profile leaves the step to the game (fps_target 0, Tears of the Kingdom on Switch 2)
        gets the Frame rate row with Game's own first and as the default, and Variable frame rate at 60 or 120"""
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings.nacp, 'languages', return_value=['en-US']):
            p = Path(tmp) / 'main.fixups.tsv'
            for header, has in [('# FPS_STATE_OFF\t0x3c34000\n# FRAME_STEP_VARIABLE\t1\n', True), ('# FPS_STATE_OFF\t0x3c34000\n', False)]:
                p.write_text(header)
                for platform in ('ios', 'mac'):
                    with patch.dict(settings.os.environ, {'SETTINGS_PLATFORM': platform, 'GFXAPI': 'nvn'}):
                        rows = {s['env']: s for s in settings.build('0400F2C0115B6001', tmp, 'unused')['settings']}
                    self.assertEqual('DM_FPS_TARGET' in rows, has, (header, platform))
                    if not has: continue
                    self.assertEqual(rows['DM_FPS_TARGET']['default'], '0', platform)
                    self.assertEqual(rows['DM_FPS_TARGET']['options'], [['0', "Game's own"], ['30', '30 fps'], ['60', '60 fps'], ['120', '120 fps']], platform)
                    self.assertEqual(rows['DM_VARIABLE_STEP']['limits'], [['DM_FPS_TARGET=60|120', 'Works at 60 or 120 fps.']], platform)

class ChoicesThatWork(unittest.TestCase):
    """No choice that does nothing or runs something else: the stubs' capabilities (patches.py) take away the choices they do not follow"""
    def rows(self, gid, header):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings.nacp, 'languages', return_value=['en-US']), \
                patch.dict(settings.os.environ, {'SETTINGS_PLATFORM': 'mac', 'GFXAPI': 'nvn'}):
            (Path(tmp) / 'main.fixups.tsv').write_text(''.join(f'# {k}\t{v}\n' for k, v in header.items()))
            return {s['env']: s for s in settings.build(gid, tmp, 'unused')['settings']}

    def test_120_needs_variable_frame_rate_without_a_120_hz_step(self):
        """loader.c dm_fps_state_apply: 120 without measured intervals takes FRAME_STEP_120, else it runs 60"""
        totk = self.rows('0400F2C0115B6001', {'FPS_STATE_OFF': '0x3c34000', 'FRAME_STEP_VARIABLE': 1})['DM_FPS_TARGET']
        self.assertEqual(totk['option_limits'], {'120': ['DM_VARIABLE_STEP=1', '120 fps needs Variable frame rate on.']})
        self.assertIn(['120', '120 fps'], totk['options'])   # listed, grayed while Variable frame rate is off
        self.assertEqual(totk['note'], '')   # the note column stays the row's own
        oot = self.rows('0400486024DEC000', {'FRAME_STEP_120': 1, 'FRAME_STEP_VARIABLE': 1})['DM_FPS_TARGET']
        self.assertNotIn('option_limits', oot)   # ticks of 1/120 s: 120 holds without measured intervals
        nier = self.rows('010056B015FE8000', {})['DM_FPS_TARGET']
        self.assertNotIn('option_limits', nier)   # no 120 offered, so nothing to say about it

    def test_variable_frame_rate_is_basic_and_shown_off_outside_60_and_120(self):
        rows = self.rows('0400F2C0115B6001', {'FPS_STATE_OFF': '0x3c34000', 'FRAME_STEP_VARIABLE': 1})
        v = rows['DM_VARIABLE_STEP']
        self.assertEqual((v.get('level'), 'needs' in v, v['limits']), ('basic', False, [['DM_FPS_TARGET=60|120', 'Works at 60 or 120 fps.']]))
        self.assertEqual(list(rows).index('DM_VARIABLE_STEP'), list(rows).index('DM_FPS_TARGET') + 1)

    def test_render_scale_and_dynamic_resolution_only_where_they_act(self):
        base = {'RENDER_SCALE': '3', 'DYNAMIC_RESOLUTION': 1}
        rows = self.rows('010012101468C000', base)
        self.assertEqual((rows['DM_RENDER_SCALE']['min'], rows['DM_RENDER_SCALE']['note'], 'limits' in rows['DM_RENDER_SCALE'], 'limits' in rows['DM_DYNAMIC_RESOLUTION']), (0.5, '', False, False))
        rows = self.rows('010012101468C000', dict(base, RENDER_SCALE_ABOVE_ONE=1, RESOLUTION_DOCKED=1, DYNAMIC_RESOLUTION_ABOVE_ONE=1))
        self.assertEqual((rows['DM_RENDER_SCALE']['min'], rows['DM_RENDER_SCALE']['max']), (1.0, 3.0))
        self.assertIn('lower scales look the same as 100%', rows['DM_RENDER_SCALE']['note'])
        self.assertEqual(rows['DM_RENDER_SCALE']['limits'], [['DM_OPMODE=1', 'No effect in Handheld mode.']])
        self.assertEqual(rows['DM_DYNAMIC_RESOLUTION']['limits'], [['DM_OPMODE=1', 'No effect in Handheld mode.'], ['DM_RENDER_SCALE>1', 'Changes nothing at 100% render scale or below.']])
        self.assertFalse('needs' in rows['DM_RENDER_SCALE'] or 'needs' in rows['DM_DYNAMIC_RESOLUTION'])   # shown off with the note, never hidden
        rows = self.rows('01006BB00C6F0000', dict(base, RENDER_SCALE_ABOVE_ONE=1, RESOLUTION_DOCKED=1))
        self.assertEqual(rows['DM_DYNAMIC_RESOLUTION']['limits'], [['DM_OPMODE=1', 'No effect in Handheld mode.']])

    def test_needs_forms_are_strict(self):
        self.assertEqual(settings.meta('needs=DM_OPMODE=1@fixups:X&DM_RENDER_SCALE>1@!fixups:Y', 1), {'needs': 'DM_OPMODE=1@fixups:X&DM_RENDER_SCALE>1@!fixups:Y'})
        self.assertEqual(settings.meta('option_limits=120:DM_VARIABLE_STEP=1@!fixups:FRAME_STEP_120#Why.', 1),
                         {'option_limits': '120:DM_VARIABLE_STEP=1@!fixups:FRAME_STEP_120#Why.'})
        self.assertEqual(settings.meta('limits=DM_OPMODE=1#No effect in Handheld mode.&DM_RENDER_SCALE>1@fixups:X#Why.', 1), {'limits': 'DM_OPMODE=1#No effect in Handheld mode.&DM_RENDER_SCALE>1@fixups:X#Why.'})
        for bad in ('needs=DM_OPMODE', 'needs=DM_OPMODE=1&', 'option_limits=DM_VARIABLE_STEP=1#x', 'option_limits=120:DM_VARIABLE_STEP=1', 'limits=DM_OPMODE=1', 'needs=DM_RENDER_SCALE>x'):
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                settings.meta(bad, 1)


class UpscalerSetting(unittest.TestCase):
    def test_only_for_games_naming_their_upscaler(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(settings.nacp,'languages',return_value=['en-US']):
            root=Path(tmp)
            (root/'main.fixups.tsv').write_text('')
            profiles=root/'profiles'
            # Synthetic working profiles matching build_ipa_from_nsp.py's generated shader_map.tsv:
            # an NDSR compute shader (#NDSR@0x...) enables DM_UPSCALER; a profile without one does not.
            for gid,rows,shown in [
                ('040074A01BF12000','package\tindex\tstage\tdm_ctl_sha16\tsource\ncs.bin\t0\tcompute\t0123456789abcdef\t/Lib/agl/ndsr.bin#NDSR@0x0\n',True),
                ('040077201BE50000','package\tindex\tstage\tdm_ctl_sha16\tsource\ncs.bin\t0\tcompute\tfedcba9876543210\t/ndsr/upscale.bin#NDSR@0x100\n',True),
                ('010056B015FE8000','',False),
            ]:
                pdir=profiles/gid; pdir.mkdir(parents=True)
                (pdir/'game.tsv').write_text((Path(settings.__file__).resolve().parent/gid/'game.tsv').read_text(encoding='utf-8'),encoding='utf-8')
                if rows:(pdir/'shader_map.tsv').write_text(rows,encoding='utf-8')
                with patch.dict(settings.os.environ,{'DM_GAMES_DIR':str(profiles),'DM_GAMES_FIRST':'1'}):
                    up=[s for s in settings.build(gid,tmp,'unused')['settings'] if s['env']=='DM_UPSCALER']
                self.assertEqual(bool(up),shown,gid)
                if up:self.assertEqual((up[0]['default'],up[0]['options']),('game',[['game',"Game's own"],['metalfx','MetalFX']]))


class Arm32Modules(unittest.TestCase):
    def test_module_helpers_find_arm32_guest_images_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('main.bin', 'main.tr.bin', 'sdk.bin', 'sdk.tr.bin', 'subsdk2.bin', 'subsdk0.bin', 'subsdk0.tr.bin'):
                (root / name).write_bytes(b'x')
            self.assertEqual([p.name for p in settings.game_modules(root)], ['main.bin'])
            self.assertEqual([p.name for p in settings.sdk_modules(root)], ['sdk.bin', 'subsdk0.bin', 'subsdk2.bin'])


if __name__=='__main__':unittest.main()
