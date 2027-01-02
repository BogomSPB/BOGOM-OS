# SPDX-License-Identifier: AGPL-3.0-only
"""Парная проверка самостоятельно найденного условия и всей исходной задачи."""
from information_memory import Scope
from inner_composition import matches
from inner_goals import Audit, binding
from inner_memory import hold
from inner_model import Pause
from inner_skills import retain
from inner_subgoal import VERSION, earlier
from inner_task import limits
from semantic_memory import digest


def plan(api,episode,scope,goal,after,limit,preserve):
    proposal = api.plan_task(episode,scope,goal,after=after,limit=limit,preserve=preserve,skills=[])
    if proposal['status']!='plan':
        return proposal
    rule = proposal.get('subgoal')
    if not rule or rule['status']!='candidate':
        reason = rule['status'] if rule else 'direct' if proposal['actions'] else 'already_met'
        return hold('no_subgoal',reason=reason,episode=episode,proposal=proposal)
    row,setup,_ = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'],episode=episode)
    old = earlier(api,episode,row['model'],rule['condition'])
    # При совпадении с прежней целью проверка всё равно нужна заново.
    rule.update(previous=old,new=old is None,model=digest(row['model']),scope=setup['scope'])
    price = sum(len(w)+1 for w in branches(proposal))
    return hold('proposed',episode=episode,proposal=proposal,cost=2*price,with_reference=3*price)


def branches(proposal):
    rule = proposal['subgoal']
    return [tuple(proposal['task']['after']+case['prefix']+rule['finish']) for case in rule['cases']]


class Contrast(Audit):
    slot = 'mission'

    def __init__(self,proposal,reference):
        super().__init__(proposal,branches(proposal),reference)
        self.report.update(kind='verification',contrast=VERSION,word=list(self.words[-1]),
                           reference=reference.root if reference else None)

    def inspect(self,study):
        try:
            super().inspect(study)
        except Pause as exc:
            # При расхождении с уже сохранённым префиксом observe останавливает
            # серию до добавления кадра. Сохраняем также причину опровержения.
            if str(exc)=='inconsistent' and study.review and study.review['differences']:
                self.report.update(refuted=True,word=list(study.pending),
                                   differences=study.review['differences'])
            raise
        if self.report['refuted']:
            raise Pause('refuted')
        if not self.report['observed']:
            return
        proposal = self.report['proposal']
        rule = proposal['subgoal']
        rows = []
        for word in self.words:
            # Все ветви только что оплачены и проверены observe с обеих сторон.
            before = study.samples[word[:-len(rule['finish'])]]
            after = study.samples[word]
            rows.append(dict(condition=matches(rule['condition'],before),
                             achieved=matches(proposal['task']['goal'],after)))
        self.report['outcomes'] = rows
        if any(r['condition']!=case['ready'] or r['achieved']!=case['ready']
               for r,case in zip(rows,rule['cases'])):
            self.report['refuted'] = True
            raise Pause('refuted')


def result(api,episode,scope):
    if type(scope) is not Scope:
        return hold('changed')
    row,_,_ = api._load(episode,scope,current=True)
    audit = row.get('mission',{})
    if audit.get('contrast')!=VERSION:
        return hold('no_check' if row['status']=='model' else row['status'],episode=episode)
    def report(status,**details):
        return hold(status,episode=episode,spent=row['spent'],audit=audit,localised=False,**details)
    if audit['refuted']:
        return report('refuted',model_status=row['status'])
    if row['status']!='model':
        return report(row['status'])
    if audit['external'] not in ('matched','not_requested'):
        return report('reference_conflict' if audit['external']=='conflict' else 'reference_unverified')
    if not audit['observed'] or audit['checked']!=audit['required']:
        return report('incomplete')
    if digest(row['model'])!=audit['proposal']['subgoal']['model']:
        return report('model_changed')
    if api.skill(episode)['status']!='available':
        return report('basis_changed')
    return report('verified_on_copy',skill=episode,external=audit['external'])


def verify(api,episode,scope,goal,after,limit,preserve,read,reference,budget):
    limits(read,budget,1)
    forecast = plan(api,episode,scope,goal,after,limit,preserve)
    if forecast['status']!='proposed':
        return forecast
    row,setup,samples = api._load(episode,scope,current=True)
    if row['status']!='model':
        return hold(row['status'],episode=episode)
    roots = tuple(setup['roots'])
    valid = binding(reference,read,roots)
    if valid not in ('not_requested','pending'):
        return hold('reference_unverified',episode=episode,external=valid,spent=0)
    needed = forecast['cost' if reference is None else 'with_reference']
    if needed>budget:
        return hold('budget',episode=episode,needed=needed,spent=0)
    proposal = forecast['proposal']
    audit = Contrast(proposal,reference)
    new = api._run(api.memory.get(episode).origin['title'],scope,setup['actions'],read,
                   roots,budget,setup['depth'],prior=(episode,row['model'],samples),audit=audit)
    if (new['status']=='model' and audit.report['observed'] and not audit.report['refuted']
            and audit.report['external'] in ('matched','not_requested')
            and digest(new['model'])==proposal['subgoal']['model']):
        retain(api,new['episode'],scope,proposal)
    outcome = result(api,new['episode'],scope)
    # Даже если во время проверки отозвали основание или появилась новая
    # версия, уже полученные наблюдения относятся к цене этой попытки.
    if 'spent' not in outcome:
        record = api.memory.get(new['episode']).active('inner_result')[0].data
        outcome['spent'] = record['spent']
    return outcome
