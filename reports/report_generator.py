"""One canonical summary. No raw evidence leaves storage or reaches a provider."""
from datetime import datetime,timedelta,timezone
from analytics.aggregator import aggregate_period,load_period
from pipeline.contracts import ReportSummary,now_utc,utc


def build_summary(db,settings,run_id,model_version,as_of,source_status):
    end=datetime.fromisoformat(utc(as_of))
    if end.time()!=datetime.min.time():
        raise ValueError('as_of must be midnight UTC, exclusive calendar boundary')
    start=end-timedelta(days=7);previous=start-timedelta(days=7)
    current_rows=load_period(db,settings.brand,model_version,start.isoformat(),end.isoformat(),settings.mode=='demo')
    previous_rows=load_period(db,settings.brand,model_version,previous.isoformat(),start.isoformat(),settings.mode=='demo')
    current=aggregate_period(current_rows);prev=aggregate_period(previous_rows)
    freshness={r['source']:r['latest'] for r in db.execute('SELECT source,MAX(timestamp) latest FROM mentions_v2 WHERE brand=? AND timestamp<? AND synthetic=? GROUP BY source',(settings.brand.casefold(),end.isoformat(),int(settings.mode=='demo')))}
    degraded=any(x['status']!='complete' for x in source_status.values()) or current.failed>0 or current.missing>0 or not current.eligible
    return ReportSummary(brand=settings.brand,run_id=run_id,status='degraded' if degraded else 'complete',mode=settings.mode,as_of=end.isoformat(),generated_at=now_utc(),period_start=start.isoformat(),previous_start=previous.isoformat(),model_version=model_version,current=current,previous=prev,health_change=current.health_index-prev.health_index if current.health_index is not None and prev.health_index is not None else None,source_status=source_status,freshness=freshness,evidence_ids=[r['id'] for r in current_rows],limitations=['Synthetic fixture output; no ML quality claim.' if settings.mode=='demo' else 'Unrepresentative source sample; no population or causal claim.','Health index = 50 × (1 + mean signed overall label), minimum 3 scored mentions; heuristic, not validated KPI.','Missing days remain gaps. ABSA is separate and unavailable unless a validated extractor is supplied.','No external alerts or LLM narrative were sent.'])


def deterministic_narrative(summary):
    c=summary.current
    return f"{c.eligible} eligible mentions; {c.scored} scored, {c.abstained} abstained, {c.failed} failed, {c.missing} missing. Coverage: {format(c.coverage,'.1%') if c.coverage is not None else 'unavailable'}. Health index: {format(c.health_index,'.2f') if c.health_index is not None else 'unavailable'}. This is descriptive evidence; no next-week forecast is inferred."


def grounded_narrative(summary,provider=None):
    """Optional provider can select evidence keys, never supply unchecked prose or numbers."""
    fallback=deterministic_narrative(summary)
    if provider is None:return fallback,'deterministic','provider_disabled'
    try:
        from pydantic import BaseModel,ConfigDict
        class Selection(BaseModel):
            model_config=ConfigDict(extra='forbid')
            evidence_ids:list[str]
        selected=Selection.model_validate(provider(summary.model_dump(exclude={'evidence_ids'})))
        if not set(selected.evidence_ids)<=set(summary.evidence_ids):raise ValueError('unknown evidence')
        return fallback,'validated_template','provider evidence validated; narrative remains canonical'
    except Exception:
        return fallback,'deterministic','provider_output_invalid'
