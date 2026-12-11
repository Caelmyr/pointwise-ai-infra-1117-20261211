from random import Random


def observation(seed=12, blocks=1, name='routine'):
    rng = Random(seed)
    readings = []
    gains = dict(A=1,B=2,C=3,D=4)
    levels = [rng.randrange(15,60) for _ in range(4)]
    for block in range(blocks):
        for index in range(8):
            common = -1 if index & 1 else 1
            differences = ((-1 if (index & bits).bit_count() % 2 else 1) for bits in (2,3,4,5))
            cells = {head:gains[head] * (offset + common + part)
                     for head,offset,part in zip(gains,levels,differences)}
            readings.append({'tile':f'plate-{block:04d}-{index}', 'clear':True, 'heads':cells})
    return {'survey':name,'gains':gains,'readings':readings,'isolated_pair':['C','D']}


def arrival(session, item, group):
    return {'job':f'{session}.{item}','session':session,'tile':item,'group':group}


def joint_witness(pair=None, amplitude=0, common=4, noise=3, rows=16, compensate=False,
                  name='joint', isolated=('C', 'D')):
    """A deterministic witness with controllable common and same-pair variation.

    Every row pattern is a Walsh sign vector over ``rows`` tiles, so the
    patterns are zero-mean and mutually orthogonal.  The base gives every head
    the same variance and every pair the same covariance: per-head means and
    variances cannot separate a shared batch change from a pair fault.  ``pair``
    adds a component shared by only those two heads.  With ``compensate`` their
    independent noise is reduced so the per-head variances stay equal, which is
    exactly the case where single-head summaries look normal.
    """
    if pair not in (None, 'AB', 'CD'):
        raise ValueError('pair must be AB, CD or None')
    if rows < 8 or rows & (rows - 1):
        raise ValueError('rows must be a power of two of at least eight')
    def walsh(mask, index):
        return -1 if (index & mask).bit_count() % 2 else 1
    independent = {'A': 2, 'B': 4, 'C': 8, 'D': 3}
    cells = []
    for index in range(rows):
        row = {head: common * walsh(1, index) + noise * walsh(independent[head], index)
               for head in 'ABCD'}
        if pair:
            extra = amplitude * walsh(5, index)
            for head in pair:
                row[head] += extra
                if compensate:
                    # Shrink the independent part so the head variance stays
                    # level with the other two heads: single-head variance
                    # summaries cannot see the pair component at all.
                    if amplitude > noise:
                        raise ValueError('compensated amplitude cannot exceed noise')
                    remaining = (noise * noise - amplitude * amplitude) ** 0.5
                    row[head] += (remaining - noise) * walsh(independent[head], index)
        cells.append(row)
    levels = dict(A=40, B=45, C=50, D=55)
    return {'survey': name, 'gains': dict(A=1, B=1, C=1, D=1), 'isolated_pair': list(isolated),
            'readings': [{'tile': f'{name}-{index:02d}', 'clear': True,
                          'heads': {head: round(levels[head] + row[head]) for head in 'ABCD'}}
                         for index, row in enumerate(cells)]}


def measure(item, mode, nonce='main'):
    probe = 'reference' if mode == 'reference' else 'heads-' + item['group'].lower()
    return {'scan':item['job']+'.'+nonce,'job':item['job'],'session':item['session'],'tile':item['tile'],
            'probe':probe,'values':[3000,3200]}


def disturbance(seed, survey):
    shuffled = dict(survey, readings=list(survey['readings']))
    rng = Random(seed)
    rng.shuffle(shuffled['readings'])
    original = shuffled['readings'][0]
    shuffled['readings'].append(original)
    case = seed % 4
    if case == 0:
        bad = {**original, 'heads':dict(original['heads'], A=9999)}
        shuffled['readings'].append(bad)
    elif case == 1:
        shuffled['readings'] = [dict(row, clear=False) for row in shuffled['readings']]
    elif case == 2:
        shuffled['gains'] = dict(shuffled['gains'], B=0)
    else:
        shuffled['readings'] = [dict(row, heads={k:v for k,v in row['heads'].items() if k!='C'})
                                for row in shuffled['readings']]
    return shuffled
