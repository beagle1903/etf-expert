from copy import deepcopy
from datetime import date, timedelta
import json

import pytest

from test_build_portfolio import fund, profile
from test_cli import invoke, write
from build_portfolio import build
from refresh_evidence import apply_refresh, make_refresh
from screen_etfs import Filters, compare, report as screening_report


FILTERS = Filters(date(2026, 11, 18))


def cohort():
    records = [fund(s, 10) for s in 'ABCDEFGHI']
    records[1]['annual_fees'] = []
    records[2]['annual_fees'][0]['as_of'] = None
    records[3]['annual_fees'][0]['as_of'] = '2026-01-01'
    records[4]['annual_fees'][0]['as_of'] = '2026-12-31'
    records[5]['annual_fees'].append({**records[5]['annual_fees'][0], 'annual_basis_points': 20})
    records[6]['annual_fees'].append({**records[6]['annual_fees'][0], 'as_of': '2026-12-31', 'annual_basis_points': 30})
    records[7]['conflicts'] = ['exposure']
    records[7]['conflicting_claims'] = [{'field': 'exposure', 'value': 'Alternate', 'source': {'url': 'https://example.org/other'}}]
    records[8] = {'listing': records[8]['listing'], 'review_status': 'missing'}
    return {'records': records, 'attempts': [{'error': 'HTTP 403', 'collected_at_utc': '2026-11-18T00:00:00Z'}],
            'discovery': {'source_date': '2026-11-17'}}


def test_all_states_full_cohort_context_and_no_policy_change():
    snapshot = cohort()
    before = deepcopy(snapshot)
    screen = screening_report(compare(snapshot['records'], FILTERS), FILTERS)
    allocation = build(snapshot['records'], profile())
    report, worksheet = make_refresh(snapshot, FILTERS)
    assert snapshot == before
    assert len(report['listings']) == 9 and report['scope'] == 'full_cohort'
    assert report['prior_snapshot'] == snapshot
    rows = report['listings']
    assert rows[0]['disposition'] == rows[6]['disposition'] == 'no_refresh_required'
    assert rows[1]['fields']['annual_fees']['issues'] == ['missing']
    for index, state in ((2, 'undated'), (3, 'stale'), (4, 'future_only'), (5, 'conflicting')):
        assert state in rows[index]['fields']['annual_fees.ter']['issues']
        assert not rows[index]['fields']['annual_fees.ter']['usable']
    assert rows[6]['fields']['annual_fees.ter']['future_alongside_usable_history']
    assert rows[6]['comparison_ready']
    assert rows[7]['fields']['exposure']['issues'] == ['conflicting']
    assert worksheet['scope'] == 'affected_listings_subset'
    assert [r['symbol'] for r in worksheet['rows']] == list('BCDEFHI')
    assert all(r['review'] is None and r['review_note'] is None for r in worksheet['rows'])
    assert worksheet['prior_attempts'] == snapshot['attempts']
    assert worksheet['rows'][-2]['prior_record']['conflicting_claims'] == snapshot['records'][7]['conflicting_claims']
    result = apply_refresh(snapshot, worksheet)
    assert result['records'] == snapshot['records']
    assert result['attempts'] == snapshot['attempts']
    assert screening_report(compare(result['records'], FILTERS), FILTERS) == screen
    assert build(result['records'], profile()) == allocation


def test_boundary_and_bond_field_diagnostics():
    record = fund('BOND', 10, strategy='bond')
    record['annual_fees'][0]['as_of'] = (FILTERS.as_of - timedelta(days=180)).isoformat()
    record['bond_risk']['duration_as_of'] = '2026-01-01'
    record['bond_risk']['credit_as_of'] = None
    record['currency_hedge'] = {'target': 'EUR', 'as_of': '2026-12-31', 'source': record['listing_source']}
    report, _ = make_refresh({'records': [record]}, FILTERS)
    fields = report['listings'][0]['fields']
    assert fields['annual_fees.ter']['usable']
    assert 'stale' in fields['duration']['issues']
    assert 'undated' in fields['credit']['issues']
    assert 'future_only' in fields['currency_hedge']['issues']
    report, _ = make_refresh({'records': [record]}, Filters(FILTERS.as_of, 179))
    assert 'stale' in report['listings'][0]['fields']['annual_fees.ter']['issues']


def test_explicit_update_keeps_unaffected_unreviewed_and_history():
    snapshot = cohort()
    _, worksheet = make_refresh(snapshot, FILTERS)
    row = worksheet['rows'][2]  # stale D
    row['review'] = {k: deepcopy(v) for k, v in row['prior_record'].items() if k != 'listing'}
    row['review']['annual_fees'].append({'metric': 'ter', 'annual_basis_points': 9, 'as_of': '2026-11-18'})
    row['review_note'] = 'Manually checked dated issuer fee; retain the older observation.'
    worksheet['attempts'].append({'url': 'https://example.org/new', 'error': 'timeout'})
    before = deepcopy((snapshot, worksheet))
    result = apply_refresh(snapshot, worksheet)
    assert (snapshot, worksheet) == before
    assert len(result['records']) == 9
    assert result['records'][:3] == snapshot['records'][:3]
    assert result['records'][4:] == snapshot['records'][4:]
    assert result['records'][3]['annual_fees'] == row['review']['annual_fees']
    assert result['refresh_history'][0]['reviews'][0]['prior_record'] == snapshot['records'][3]
    assert result['attempts'] == snapshot['attempts'] + worksheet['attempts']
    assert worksheet['rows'][0]['review'] is None


@pytest.mark.parametrize('change', ['source', 'drop', 'outside', 'context', 'fee', 'conflicts', 'conflicting_claims', 'note'])
def test_rejects_context_damage_and_silent_claim_resolution(change):
    snapshot = cohort()
    _, worksheet = make_refresh(snapshot, FILTERS)
    if change == 'source':
        snapshot['attempts'].append({'error': 'new'})
    elif change == 'drop':
        worksheet['rows'].pop()
    elif change == 'outside':
        worksheet['listings'].append(fund('Z', 1)['listing'])
    elif change == 'context':
        worksheet['rows'][0]['prior_record']['exposure'] = 'edited'
    else:
        row = worksheet['rows'][-2] if change in ('conflicts', 'conflicting_claims') else worksheet['rows'][2]
        row['review'] = {k: deepcopy(v) for k, v in row['prior_record'].items() if k != 'listing'}
        row['review_note'] = 'Reviewed manually'
        if change == 'note':
            row['review_note'] = None
        else:
            row['review'].pop('annual_fees' if change == 'fee' else change)
    with pytest.raises(ValueError):
        apply_refresh(snapshot, worksheet)


def test_cli_round_trip_inputs_and_collision_guards(tmp_path):
    path = write(tmp_path / 'snapshot.json', cohort())
    original = path.read_bytes()
    report, worksheet, output = [tmp_path / name for name in ('report.json', 'worksheet.json', 'new.json')]
    invoke(tmp_path, 'refresh', 'report', path, '--as-of', '2026-11-18', '--max-age-days', 180,
           '--output', report, '--worksheet', worksheet)
    report_bytes, worksheet_bytes = report.read_bytes(), worksheet.read_bytes()
    invoke(tmp_path, 'refresh', 'apply', path, worksheet, '--output', output)
    assert json.loads(output.read_text())['records'] == cohort()['records']
    assert path.read_bytes() == original and worksheet.read_bytes() == worksheet_bytes
    invoke(tmp_path, 'refresh', 'report', path, '--as-of', '2026-11-18', '--output', report,
           '--worksheet', worksheet, status=2)
    assert report.read_bytes() == report_bytes and worksheet.read_bytes() == worksheet_bytes
    invoke(tmp_path, 'refresh', 'report', path, '--as-of', '2026-11-18', '--output', path,
           '--worksheet', tmp_path / 'unused.json', status=2)
    assert path.read_bytes() == original
    invoke(tmp_path, 'refresh', 'report', path, '--as-of', 'bad', '--output', report, '--worksheet', worksheet, status=2)
    invoke(tmp_path, 'refresh', 'report', path, '--as-of', '2026-11-18', '--max-age-days', -1,
           '--output', tmp_path / 'negative.json', '--worksheet', tmp_path / 'negative-worksheet.json', status=2)

def test_empty_subset_and_previously_reviewed_strategy():
    snapshot = {'records': [fund('A', 10)]}
    report, worksheet = make_refresh(snapshot, FILTERS)
    assert report['affected_listing_count'] == 0 and worksheet['rows'] == []
    assert apply_refresh(snapshot, worksheet)['records'] == snapshot['records']
    snapshot['records'][0]['reviewed_strategy'] = 'equity'
    snapshot['records'][0]['annual_fees'][0]['as_of'] = '2026-01-01'
    _, worksheet = make_refresh(snapshot, FILTERS)
    row = worksheet['rows'][0]
    row['review'] = {k: deepcopy(v) for k, v in row['prior_record'].items() if k != 'listing'}
    row['review_note'] = 'Reviewed strategy and old evidence remain as recorded.'
    assert apply_refresh(snapshot, worksheet)['records'] == snapshot['records']
