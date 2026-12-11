from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from crosslight.console import Station
from crosslight.exercises.samples import arrival, measure, observation


class LineCase(unittest.TestCase):
    def setUp(self):
        tree = TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.directory = Path(tree.name)
        self.path = self.directory / 'line.sqlite3'
        self.station = Station(self.path)

    def opened(self, route='inline', name='day'):
        self.station.diagnose(observation())
        return self.station.plan({'session':name,'survey':'routine','route':route})

    def ready(self, item='tile-1', group='AB', mode='inline', name='day'):
        job = self.station.queue(arrival(name,item,group))
        scan = self.station.read_scan(measure(job,mode))
        return job, scan
