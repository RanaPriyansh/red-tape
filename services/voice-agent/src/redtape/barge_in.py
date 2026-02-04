"""
Barge-In Handler for RedTape.

Implements the Two-Step Conference Handoff:
1. Update existing call (bot leg) to join a conference
2. Dial user's phone and connect them to the same conference
3. Send SMS notification

Reference: SPEC.md Section 5.2
"""

import logging
import os
from dataclasses import dataclass
from typing import Final, Optional

logger = logging.getLogger("redtape.barge_in")


# TwiML templates for conference bridging
CONFERENCE_TWIML_BOT_LEG: Final[str] = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Dial>
        <Conference 
            startConferenceOnEnter="true" 
            endConferenceOnExit="false"
            beep="false"
            waitUrl="http://twimlets.com/holdmusic?Bucket=com.twilio.music.soft"
        >
            redtape_{call_sid}
        </Conference>
    </Dial>
</Response>"""

CONFERENCE_TWIML_USER_LEG: Final[str] = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="alice">RedTape: A representative is on the line. Connecting you now.</Say>
    <Dial>
        <Conference
            startConferenceOnEnter="true"
            endConferenceOnExit="true"
            beep="false"
        >
            redtape_{call_sid}
        </Conference>
    </Dial>
</Response>"""

# SMS notification message
SMS_NOTIFICATION: Final[str] = (
    "🔴 RedTape: A human answered your hold call! "
    "You're being connected now."
)


@dataclass
class TwilioConfig:
    """Twilio API configuration."""
    account_sid: str
    auth_token: str
    phone_number: str  # RedTape's Twilio phone number
    
    @classmethod
    def from_env(cls) -> "TwilioConfig":
        """Load configuration from environment variables."""
        account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "")
        auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "")
        phone_number = os.environ.get("TWILIO_PHONE_NUMBER", "")
        
        if not account_sid or not auth_token:
            logger.warning("Twilio credentials not configured")
        
        return cls(
            account_sid=account_sid,
            auth_token=auth_token,
            phone_number=phone_number,
        )


class TwilioClient:
    """
    Wrapper around Twilio REST API for barge-in operations.
    
    Handles:
    - Conference handoff (bot leg + user leg)
    - SMS notifications
    
    Usage:
        client = TwilioClient.from_env()
        await client.patch_user_in(call_sid, user_phone)
    """
    
    def __init__(self, config: TwilioConfig) -> None:
        """
        Initialize the Twilio client.
        
        Args:
            config: Twilio API configuration
        """
        self.config = config
        self._client = None
        
        # Lazy import to avoid dependency if not using Twilio features
        try:
            from twilio.rest import Client
            if config.account_sid and config.auth_token:
                self._client = Client(config.account_sid, config.auth_token)
                logger.info("Twilio client initialized")
            else:
                logger.warning("Twilio client not initialized (missing credentials)")
        except ImportError:
            logger.warning("Twilio SDK not installed")
    
    @classmethod
    def from_env(cls) -> "TwilioClient":
        """Create TwilioClient from environment variables."""
        return cls(TwilioConfig.from_env())
    
    @property
    def is_configured(self) -> bool:
        """Check if Twilio is properly configured."""
        return self._client is not None
    
    async def patch_user_in(
        self,
        call_sid: str,
        user_phone: str,
        *,
        send_sms: bool = True
    ) -> bool:
        """
        Execute the Two-Step Conference Handoff.
        
        Step A: Update the existing bot call to join a conference
        Step B: Dial the user and connect them to the same conference
        
        Args:
            call_sid: SID of the existing call (bot leg)
            user_phone: User's phone number to dial
            send_sms: Whether to send SMS notification
        
        Returns:
            True if handoff was initiated successfully
        """
        if not self.is_configured:
            logger.error("Cannot patch user in: Twilio not configured")
            return False
        
        if not user_phone:
            logger.error("Cannot patch user in: No user phone number")
            return False
        
        logger.info(f"[{call_sid}] Initiating barge-in handoff to {user_phone}")
        
        try:
            # Step A: Update the bot leg to join conference
            await self._update_bot_leg(call_sid)
            
            # Step B: Dial the user and connect to conference
            await self._dial_user_leg(call_sid, user_phone)
            
            # Optional: Send SMS notification
            if send_sms:
                await self._send_sms_notification(user_phone)
            
            logger.info(f"[{call_sid}] Barge-in handoff initiated successfully")
            return True
            
        except Exception as e:
            logger.error(f"[{call_sid}] Barge-in handoff failed: {e}")
            return False
    
    async def _update_bot_leg(self, call_sid: str) -> None:
        """
        Step A: Update the existing call to join a conference.
        
        This redirects the call from the Media Stream to a Conference room.
        """
        twiml = CONFERENCE_TWIML_BOT_LEG.format(call_sid=call_sid)
        
        logger.debug(f"[{call_sid}] Updating bot leg to conference")
        
        # Note: Twilio client is synchronous, but we're in async context
        # In production, consider using run_in_executor for true async
        self._client.calls(call_sid).update(twiml=twiml)
        
        logger.info(f"[{call_sid}] Bot leg updated to conference")
    
    async def _dial_user_leg(self, call_sid: str, user_phone: str) -> str:
        """
        Step B: Dial the user and connect them to the conference.
        
        Returns:
            The SID of the new call to the user
        """
        twiml = CONFERENCE_TWIML_USER_LEG.format(call_sid=call_sid)
        
        logger.debug(f"[{call_sid}] Dialing user at {user_phone}")
        
        call = self._client.calls.create(
            to=user_phone,
            from_=self.config.phone_number,
            twiml=twiml,
        )
        
        logger.info(f"[{call_sid}] User leg initiated: {call.sid}")
        return call.sid
    
    async def _send_sms_notification(self, user_phone: str) -> None:
        """Send SMS notification to user."""
        if not self.config.phone_number:
            logger.warning("Cannot send SMS: No Twilio phone number configured")
            return
        
        try:
            message = self._client.messages.create(
                to=user_phone,
                from_=self.config.phone_number,
                body=SMS_NOTIFICATION,
            )
            logger.info(f"SMS sent to {user_phone}: {message.sid}")
        except Exception as e:
            # SMS failure shouldn't block the call handoff
            logger.warning(f"Failed to send SMS to {user_phone}: {e}")
    
    async def send_clear_event(self, stream_sid: str) -> None:
        """
        Send clear event to Twilio Media Stream.
        
        Note: This is typically done via the WebSocket, not REST API.
        This method is here for completeness but the actual implementation
        is in the WebSocket handler.
        """
        logger.debug(f"Clear event for stream {stream_sid} (handled via WebSocket)")


class BargeInHandler:
    """
    Orchestrates the barge-in sequence when a human is detected.
    
    Responsibilities:
    - Clear Twilio audio buffer (via WebSocket)
    - Initiate conference handoff (via REST API)
    - Track handoff state
    """
    
    def __init__(self, twilio_client: Optional[TwilioClient] = None) -> None:
        """
        Initialize the handler.
        
        Args:
            twilio_client: Optional TwilioClient (will create from env if not provided)
        """
        self.twilio = twilio_client or TwilioClient.from_env()
        self._pending_handoffs: set[str] = set()
    
    async def handle_barge_in(
        self,
        call_sid: str,
        stream_sid: str,
        user_phone: str,
        websocket_send_clear: Optional[callable] = None,
    ) -> bool:
        """
        Handle a barge-in event.
        
        Args:
            call_sid: The call SID
            stream_sid: The stream SID for clearing audio
            user_phone: User's phone number
            websocket_send_clear: Callback to send clear event via WebSocket
        
        Returns:
            True if handoff was initiated
        """
        if call_sid in self._pending_handoffs:
            logger.warning(f"[{call_sid}] Handoff already in progress")
            return False
        
        self._pending_handoffs.add(call_sid)
        
        try:
            # Step 1: Clear Twilio audio buffer (via WebSocket callback)
            if websocket_send_clear:
                await websocket_send_clear()
                logger.info(f"[{call_sid}] Twilio buffer cleared")
            
            # Step 2: Initiate conference handoff
            success = await self.twilio.patch_user_in(call_sid, user_phone)
            
            return success
            
        finally:
            self._pending_handoffs.discard(call_sid)
    
    def is_handoff_pending(self, call_sid: str) -> bool:
        """Check if a handoff is already in progress."""
        return call_sid in self._pending_handoffs
