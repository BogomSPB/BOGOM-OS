# SPDX-License-Identifier: AGPL-3.0-only
"""Проверенные отрезки опыта в общем журнале. Переносится способ, без допуска."""
from dataclasses import asdict

from information_search import label
from inner_memory import hold, term
from semantic_memory import digest, encode

VERSION = 'world-skill/1'
LIMIT = 16


class Index:
    """Чтение оснований в одном снимке базы, включая отзыв любого предка."""
    def __init__(self,memory,db):
        self.memory,self.db = memory,db
        self.cache = {}

    def get(self,identity):
        if identity not in self.cache:
            self.cache[identity] = self.memory._read(self.db,identity)[0]
        return self.cache[identity]

    def basis(self,identity):
        while identity:
            item = self.get(identity)
            if not item.events or not item.active('inner_start') or not item.active('inner_result'):
                return False
            if item.active('inner_withdraw'):
                return False
            link = item.active('inner_start')[0].data['previous']
            if link and link!=item.origin['parent']:
                return False
            identity = link
        return True

    def available(self,identity):
        pending,seen = [identity],set()
        while pending:
            token = pending.pop()
            if token in seen:
                continue
            seen.add(token)
            item = self.get(token)
            rows = item.active('inner_skill')
            if len(rows)!=1 or item.active('inner_skill_withdraw') or not self.basis(token):
                return False
            skill = rows[0].data
            if skill['version']!=VERSION or skill['episode']!=token:
                return False
            cue = skill.get('detour',{}).get('experience')
            if cue:
                from inner_experience import same_record
                if not same_record(self,skill['detour']['source'],cue):
                    return False
            pending.extend(skill['dependencies'])
        return True


def recall(api,identity):
    if not api.memory.path.is_file():
        return hold('no_skill',episode=identity)
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        item = index.get(identity)
        rows = item.active('inner_skill')
        if not rows:
            return hold('no_skill',episode=identity)
        return hold('available' if index.available(identity) else 'withdrawn',
                    episode=identity,skill=rows[0].data,localised=False)


def withdraw(api,identity,reason):
    if not label(reason):
        raise ValueError('missing reason')
    with api.memory.transaction(True) as db:
        item,head = api.memory._read(db,identity)
        if not item.active('inner_skill'):
            raise ValueError('unknown skill')
        if item.active('inner_skill_withdraw'):
            return False
        api.memory._append(db,identity,head,'inner_skill_withdraw',VERSION,dict(reason=reason))
        return True


def library(api,requested=None):
    """Явный список строгий. Пустой список отключает подсказки для сравнения."""
    if requested is not None:
        if (type(requested) not in (list,tuple) or len(requested)>LIMIT
                or not all(type(x) is str and x for x in requested)
                or len(set(requested))!=len(requested)):
            raise ValueError('invalid skill selection')
        if not requested:
            return []
    with api.memory.transaction() as db:
        index = Index(api.memory,db)
        ids = requested
        if ids is None:
            ids = [row[0] for row in db.execute(
                'SELECT episode FROM meanings WHERE kind=? AND term=? ORDER BY id DESC LIMIT ?',
                ('inner_skill',VERSION,4*LIMIT))]
        lessons = []
        for identity in ids:
            if not index.available(identity):
                if requested is not None:
                    return None
                continue
            lessons.append(index.get(identity).active('inner_skill')[0].data)
            if len(lessons)==LIMIT:
                break
        return lessons


def retain(api,identity,scope,plan):
    """Сохранить только законченную проверку. Пересчитать основания под блокировкой."""
    with api.memory.transaction(True) as db:
        index = Index(api.memory,db)
        item,head = api.memory._read(db,identity)
        index.cache[identity] = item
        latest = db.execute('SELECT episode FROM meanings WHERE kind=? AND term=? ORDER BY id DESC LIMIT 1',
                            ('inner_start',term(item.origin['title']))).fetchone()
        if latest!=(identity,) or not index.basis(identity):
            return False
        setup = item.active('inner_start')[0].data
        result = item.active('inner_result')[0].data
        audit = result.get('mission',{})
        actions = plan['actions']
        before = plan['task']['after']
        actual = result.get('review')
        if (setup['scope']!=asdict(scope) or result['status']!='model'
                or audit.get('kind')!='verification' or not audit['observed'] or audit['refuted']
                or audit['external'] not in ('not_requested','matched')
                or audit['word']!=before+actions or encode(audit['proposal'])!=encode(plan)
                or not actual or actual['differences']
                or encode(actual['observed'])!=encode([p['frame'] for p in plan['steps']])):
            return False
        used = list(dict.fromkeys(p['source'] for p in plan.get('parts',()) if 'source' in p))
        detour = plan.get('detour')
        if detour:
            from inner_recovery import supported
            from inner_detour import VERSION as DETOUR
            if detour['episode']!=setup['previous'] or audit['external']!='matched':
                return False
            state = index.get(setup['previous']).active('inner_result')[0].data['detour']
            if (state['version']!=DETOUR or state['phase']!='found'
                    or not supported(index,state['seed'])
                    or state['seed']['reference']!=audit['reference']
                    or encode(state['seed']['task'])!=encode(plan['task'])
                    or state['chosen']['actions']!=actions
                    or encode(state['chosen']['frames'])!=encode(actual['observed'])):
                return False
            if detour['kind']=='skill':
                used.append(detour['source'])
        if not all(index.available(token) for token in used):
            return False
        if audit.get('returned'):
            from inner_history import remember
            head = api.memory._append(db,identity,head,'inner_returned',audit['returned'],
                                      dict(source=audit['deferred_at'],external=audit['external'],
                                           episode=identity,word=before+actions))
            remember(api,db,audit['returned'])
        if not actions:
            return True
        record = dict(version=VERSION,episode=identity,scope=setup['scope'],roots=setup['roots'],
                      model=digest(result['model']),task=plan['task'],ticks=plan['ticks'],
                      frames=actual['observed'][len(before):],milestones=plan['milestones'],
                      external=audit['external'],reference=audit.get('reference'),
                      repair=plan.get('repair'),reused=plan.get('reused',0),by_effect=plan.get('by_effect',0),
                      parts=plan.get('parts',[]),dependencies=used,attempt_cost=result['spent'],
                      verification_cost=len(actual['observed'])*(2 if audit['reference'] is None else 3),
                      localised=False,executable=False)
        if audit.get('contrast'):
            rule = plan['subgoal']
            outcomes = audit.get('outcomes',[])
            if (audit['checked']!=len(rule['cases']) or len(outcomes)!=audit['checked']
                    or audit['contrast']!=rule['version'] or record['model']!=rule['model']):
                return False
            # Включаем только действительно проверенные успешные варианты.
            record['checkpoint'] = dict(version=rule['version'],condition=rule['condition'],
                                        finish=rule['finish'],prefixes=[
                before+case['prefix'] for case,out in zip(rule['cases'],outcomes)
                if case['ready'] and out['condition'] and out['achieved']])
        if detour:
            record.update(detour=detour,recovery_cost=audit['detour_spent']+result['spent'])
        api.memory._append(db,identity,head,'inner_skill',VERSION,record)
        return True
