"""Exercise the pure human-action UI state machine in the offline suite."""
from test_ui import node

def test_review_ui_state_machine():
    assert '# fail 0' in node('tests/ui/review.test.mjs', '--test', '--test-reporter=tap')
