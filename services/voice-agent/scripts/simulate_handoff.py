#!/usr/bin/env python3
"""
Mock Handoff Simulation Script for RedTape.

Verifies that the barge-in logic correctly calls the Twilio API
with proper TwiML when the state machine hits BARGE_IN.

Usage:
    python scripts/simulate_handoff.py

This script uses mocks - no real API calls are made.
"""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from redtape.barge_in import (
    TwilioClient,
    TwilioConfig,
    BargeInHandler,
    CONFERENCE_TWIML_BOT_LEG,
    CONFERENCE_TWIML_USER_LEG,
    SMS_NOTIFICATION,
)
from redtape.session import CallSession, SessionConfig, CallState
from redtape.gemini_client import ClassificationToken


def create_mock_twilio_client():
    """Create a mock Twilio REST client."""
    mock_client = MagicMock()
    
    # Mock calls(sid).update()
    mock_call_resource = MagicMock()
    mock_client.calls = MagicMock(return_value=mock_call_resource)
    
    # Mock calls.create()
    mock_new_call = MagicMock()
    mock_new_call.sid = "CA_USER_LEG_12345"
    mock_client.calls.create = MagicMock(return_value=mock_new_call)
    
    # Mock messages.create()
    mock_message = MagicMock()
    mock_message.sid = "SM_MSG_12345"
    mock_client.messages.create = MagicMock(return_value=mock_message)
    
    return mock_client


async def test_conference_handoff():
    """
    Test that barge-in correctly initiates conference handoff.
    
    Verifies:
    1. calls(call_sid).update() is called with correct TwiML
    2. calls.create() is called with correct TwiML
    3. messages.create() is called for SMS
    """
    print("=" * 60)
    print("TEST: Conference Handoff")
    print("=" * 60)
    
    # Setup
    call_sid = "CA_BOT_LEG_12345"
    user_phone = "+15551234567"
    twilio_phone = "+15559876543"
    
    # Create config and mock client
    config = TwilioConfig(
        account_sid="TEST_SID",
        auth_token="TEST_TOKEN",
        phone_number=twilio_phone,
    )
    
    twilio_client = TwilioClient(config)
    mock_client = create_mock_twilio_client()
    twilio_client._client = mock_client
    
    # Execute handoff
    print(f"\n📞 Initiating handoff for call {call_sid}")
    print(f"   User phone: {user_phone}")
    
    result = await twilio_client.patch_user_in(call_sid, user_phone)
    
    # Verify Step A: Update bot leg
    print("\n✅ Step A: Update Bot Leg to Conference")
    mock_client.calls.assert_called_with(call_sid)
    
    update_call = mock_client.calls(call_sid).update
    assert update_call.called, "calls().update() should be called"
    
    update_kwargs = update_call.call_args[1]
    expected_twiml_snippet = f"redtape_{call_sid}"
    assert expected_twiml_snippet in update_kwargs["twiml"], \
        f"TwiML should contain conference name: {expected_twiml_snippet}"
    print(f"   ✓ Called calls('{call_sid}').update()")
    print(f"   ✓ TwiML contains conference: redtape_{call_sid}")
    
    # Verify Step B: Dial user leg
    print("\n✅ Step B: Dial User Leg")
    create_call = mock_client.calls.create
    assert create_call.called, "calls.create() should be called"
    
    create_kwargs = create_call.call_args[1]
    assert create_kwargs["to"] == user_phone, f"Should dial {user_phone}"
    assert create_kwargs["from_"] == twilio_phone, f"Should use {twilio_phone}"
    assert expected_twiml_snippet in create_kwargs["twiml"], \
        "User leg TwiML should contain same conference"
    print(f"   ✓ Called calls.create(to='{user_phone}')")
    print(f"   ✓ TwiML joins same conference: redtape_{call_sid}")
    
    # Verify SMS notification
    print("\n✅ Step C: SMS Notification")
    sms_call = mock_client.messages.create
    assert sms_call.called, "messages.create() should be called"
    
    sms_kwargs = sms_call.call_args[1]
    assert sms_kwargs["to"] == user_phone
    assert "RedTape" in sms_kwargs["body"]
    print(f"   ✓ Called messages.create(to='{user_phone}')")
    print(f"   ✓ Message: {sms_kwargs['body'][:50]}...")
    
    print("\n" + "=" * 60)
    print("✅ CONFERENCE HANDOFF TEST PASSED")
    print("=" * 60)
    
    return True


async def test_state_machine_triggers_barge_in():
    """
    Test that the state machine correctly triggers barge-in
    after 2 consecutive [HUMAN_DETECTED] tokens.
    """
    print("\n" + "=" * 60)
    print("TEST: State Machine -> Barge-In Trigger")
    print("=" * 60)
    
    barge_in_event = asyncio.Event()
    barge_in_call_sid = None
    
    async def on_barge_in(session: CallSession):
        nonlocal barge_in_call_sid
        barge_in_call_sid = session.call_sid
        barge_in_event.set()
    
    config = SessionConfig(
        call_sid="CA_TEST_CALL",
        stream_sid="MZ_TEST_STREAM",
        user_phone="+15551234567",
        human_confirmations_required=2,
    )
    
    session = CallSession(
        config=config,
        gemini_api_key="test_key",
        on_barge_in=on_barge_in,
    )
    
    print(f"\n📊 Initial state: {session.state.name}")
    assert session.state == CallState.MONITORING
    
    # First human detection
    print("\n🎤 [HUMAN_DETECTED] #1")
    await session._on_classification(ClassificationToken.HUMAN_DETECTED)
    print(f"   State: {session.state.name}")
    assert session.state == CallState.CONFIRMING
    assert not barge_in_event.is_set()
    print("   ✓ Moved to CONFIRMING (no barge-in yet)")
    
    # Second human detection - should trigger barge-in
    print("\n🎤 [HUMAN_DETECTED] #2")
    await session._on_classification(ClassificationToken.HUMAN_DETECTED)
    print(f"   State: {session.state.name}")
    assert session.state == CallState.BARGE_IN
    assert barge_in_event.is_set()
    assert barge_in_call_sid == "CA_TEST_CALL"
    print("   ✓ Moved to BARGE_IN")
    print("   ✓ Barge-in callback triggered!")
    
    print("\n" + "=" * 60)
    print("✅ STATE MACHINE TRIGGER TEST PASSED")
    print("=" * 60)
    
    return True


async def test_false_alarm_reset():
    """
    Test that non-human tokens reset the state machine.
    """
    print("\n" + "=" * 60)
    print("TEST: False Alarm Reset")
    print("=" * 60)
    
    barge_in_triggered = False
    
    async def on_barge_in(session):
        nonlocal barge_in_triggered
        barge_in_triggered = True
    
    config = SessionConfig(call_sid="CA_FALSE_ALARM")
    session = CallSession(
        config=config,
        gemini_api_key="test_key",
        on_barge_in=on_barge_in,
    )
    
    # First human detection
    print("\n🎤 [HUMAN_DETECTED] - first occurrence")
    await session._on_classification(ClassificationToken.HUMAN_DETECTED)
    assert session.state == CallState.CONFIRMING
    print(f"   State: {session.state.name}")
    
    # Music interrupts - should reset
    print("\n🎵 [MUSIC] - interrupts sequence")
    await session._on_classification(ClassificationToken.MUSIC)
    assert session.state == CallState.MONITORING
    assert session._human_streak == 0
    print(f"   State: {session.state.name}")
    print("   ✓ Reset to MONITORING")
    
    # Need to start over
    print("\n🎤 [HUMAN_DETECTED] - needs to start fresh")
    await session._on_classification(ClassificationToken.HUMAN_DETECTED)
    assert session.state == CallState.CONFIRMING
    assert session._human_streak == 1  # Back to 1, not 2
    print(f"   Human streak: {session._human_streak}")
    print("   ✓ Streak reset correctly")
    
    assert not barge_in_triggered, "Should not trigger barge-in on reset"
    
    print("\n" + "=" * 60)
    print("✅ FALSE ALARM RESET TEST PASSED")
    print("=" * 60)
    
    return True


async def main():
    """Run all simulation tests."""
    print("\n" + "🔴 REDTAPE BARGE-IN SIMULATION 🔴".center(60))
    print("=" * 60)
    print("This script simulates the barge-in flow with mocked Twilio API.")
    print("No real API calls are made.\n")
    
    results = []
    
    try:
        results.append(await test_conference_handoff())
        results.append(await test_state_machine_triggers_barge_in())
        results.append(await test_false_alarm_reset())
        
        print("\n" + "=" * 60)
        print(f"🎉 ALL TESTS PASSED ({len(results)}/{len(results)})")
        print("=" * 60)
        
        print("\n📋 Summary of verified behaviors:")
        print("   • calls(call_sid).update() redirects bot to conference")
        print("   • calls.create() dials user into same conference")
        print("   • messages.create() sends SMS notification")
        print("   • 2 consecutive [HUMAN_DETECTED] triggers BARGE_IN")
        print("   • Non-human token resets state to MONITORING")
        
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        return 1
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
