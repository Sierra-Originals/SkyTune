import sys, unittest, warnings
from pathlib import Path
source=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(source))
warnings.filterwarnings('ignore',category=ResourceWarning)
patterns=['test_v34_experience.py','test_bottleneck.py','test_games.py','test_tool_health.py','test_settings_drafts.py','test_native_display.py','test_advanced_tuning.py','test_v3_release.py','test_simulator_library.py','test_desktop_controls.py','test_desktop_experience.py','test_trimline_engine.py','test_presentmon.py','test_tuning_workflows.py','test_editions.py','test_app_updates.py','test_game_profiles.py','test_insights.py','test_gpu_recovery.py','test_assistant.py','test_crash_check.py']
suite=unittest.TestSuite(unittest.defaultTestLoader.discover(str(source/'tests'),pattern=p) for p in patterns)
result=unittest.TextTestRunner(verbosity=1).run(suite)
raise SystemExit(not result.wasSuccessful())
