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
