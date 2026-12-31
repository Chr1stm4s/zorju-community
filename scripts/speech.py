from pathlib import Path
import sys
office=Path(__file__).resolve().parents[1]/'office'
sys.path.insert(0,str(office))
import speech_assets
speech_assets.ensure(office/'models')
