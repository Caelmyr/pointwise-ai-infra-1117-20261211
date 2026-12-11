from math import ceil
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from ..console import Station
from ..signals import StatsError, diagnose
from ..witness import InputError, Survey
from .samples import arrival, disturbance, measure, observation


def demo(path):
    station = Station(path)
    report = station.diagnose(observation(name='training-demo'))
    request = {'session':'day','survey':'training-demo','route':'inline'}
    shifts = station.plan(request)
    receipts = []
    for item, group in [('A-12','AB'),('CD-8','CD')]:
        data = station.queue(arrival('day',item,group))
        scan = station.read_scan(measure(data,'inline'))
        receipts.append(Station(path).out(data['job'],scan['scan']))
    return {'diagnosis':report,'session':shifts,'departures':receipts,'handoff':station.handoff('day')}


def exercise_scale(path,seed,blocks):
    station = Station(path)
    document=observation(seed,blocks,'bench-survey')
    start=perf_counter()
    checked=station.diagnose(document)
    duration=perf_counter()-start
    data=[]
    for number in range(12):
        now=perf_counter()
        name=f'run-{number}'
        station.plan({'session':name,'survey':'bench-survey','route':'reference'})
        item=station.queue(arrival(name,f'piece-{number}','CD'))
        scan=station.read_scan(measure(item,'reference'))
        if not station.out(item['job'],scan['scan'])['departed']:
            raise RuntimeError('benchmark did not commit departure')
        station.close(name)
        data.append(perf_counter()-now)
    data.sort()
    return {'seed':seed,'tiles':checked['stats']['tiles'],'seconds':duration,
            'tiles_per_second':checked['stats']['tiles']/max(duration,1e-9),
            'shift_p95_ms':data[ceil(len(data)*.95)-1]*1000,'departed':station.verify()['releases']}


def bench(seed=41,blocks=80):
    if type(blocks) is not int or not 1 <= blocks <= 800:
        raise InputError('bench blocks must be within 1 to 800')
    running=tracemalloc.is_tracing()
    if not running:
        tracemalloc.start()
    try:
        with TemporaryDirectory(prefix='crosslight-speed-') as tmp:
            one=exercise_scale(Path(tmp)/'line.db',seed,blocks)
        return {**one,'peak_bytes':tracemalloc.get_traced_memory()[1]}
    finally:
        if not running:
            tracemalloc.stop()


def fuzz(seed=41,trials=20):
    if type(trials) is not int or not 1 <= trials <= 100:
        raise InputError('fuzz trials must be within 1 to 100')
    with TemporaryDirectory(prefix='crosslight-replay-') as tmp:
        station=Station(Path(tmp)/'line.db')
        for number in range(trials):
            case=number+seed
            name=f'probing-{number}'
            data=observation(case,2,name)
            snapshot=station.diagnose(data)
            shuffled={**data,'readings':list(data['readings'])}
            rng=Random(case)
            rng.shuffle(shuffled['readings'])
            shuffled['readings'].append(shuffled['readings'][0])
            if diagnose(Survey.load(shuffled)) != snapshot:
                raise RuntimeError(f'reordered tiles changed the witness at seed {case}')
            try:
                station.diagnose(disturbance(case,data))
            except (InputError,StatsError):
                continue
            raise RuntimeError(f'quarantine never applied at seed {case}')
        status=station.verify()
    return {'seed':seed, 'trials':trials, 'rejected':trials, 'archive':status}


def rehearse(path):
    station=Station(path)
    report=station.diagnose(observation(name='shift-calibration'))
    station.plan({'survey':report['survey'],'session':'original','route':'reference'})
    pending=station.queue(arrival('original','job-13','AB'))
    scan=station.read_scan(measure(pending,'reference','ref-1'))
    shipment=station.out(pending['job'],scan['scan'])
    station.close('original')
    reopened=Station(path)
    reopened.plan({'survey':report['survey'],'session':'successor','route':'inline'})
    history=reopened.receipt(pending['job'])
    if shipment != history:
        raise RuntimeError('reopening changed the original receipt')
    return {'original':shipment,'reopened':history,'status':reopened.status(),
            'audit':reopened.audit_session('original')}


def inspect_replay(path, seed=41):
    station = Station(path)
    first = observation(seed,2,'replay-original')
    second = {**first,'survey':'replay-after','readings':first['readings'][::-1]}
    station.diagnose(first)
    station.diagnose(second)
    drift = station.drift(first['survey'],second['survey'])
    if any(value != [0,1] for row in drift['deltas'].values() for value in row.values()):
        raise RuntimeError('reverse replay changed diagnostic margins')
    return {'seed':seed,'comparison':drift}
