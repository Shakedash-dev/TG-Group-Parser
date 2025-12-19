# Name: tg_group_analyzer.py
# Description: Analyzes TG groups and output the group activities as jsons.
# Author: Shkedo
# Date: 28.6.2025

# Imports.
import argparse
import json
from telethon import TelegramClient
import os
from datetime import datetime
from dotenv import load_dotenv

# Constants.
load_dotenv()
TG_APP_API_ID = os.getenv("tg_app_api_id")
TG_APP_API_HASH = os.getenv("tg_app_api_hash")
client = TelegramClient('session', TG_APP_API_ID, TG_APP_API_HASH)
client.start()

class MessageParser:
    def __init__(self, client):
        self.client = client
        self.users_cache = {}
    
    async def get_user_name(self, user_id):
        """Get username or full name from user ID with caching"""
        if user_id in self.users_cache:
            return self.users_cache[user_id]
        
        try:
            user = await self.client.get_entity(user_id)
            if user.username:
                name = user.username
            else:
                name = f"{user.first_name or ''} {user.last_name or ''}".strip()
            self.users_cache[user_id] = name
            return name
        except:
            return f"user_{user_id}"
    
    def format_datetime(self, dt):
        """Format datetime to the required format"""
        if dt is None:
            return "Unknown time"
        try:
            return dt.strftime("%d.%m.%Y %H:%M:%S")
        except (AttributeError, ValueError) as e:
            print(f"⚠️  WARNING: Could not format datetime {dt}: {e}")
            return "Invalid time format"
    
    def safe_text_extract(self, text_obj):
        """Safely extract text from Telethon text objects"""
        if text_obj is None:
            return ""
        
        # If it's already a string, return it
        if isinstance(text_obj, str):
            return text_obj
        
        # Try to get raw_text first (for TextWithEntities)
        if hasattr(text_obj, 'raw_text'):
            return str(text_obj.raw_text) if text_obj.raw_text else ""
        
        # Try to convert to string
        try:
            return str(text_obj)
        except Exception as e:
            print(f"⚠️  WARNING: Could not extract text from {type(text_obj)}: {e}")
            return "ERROR: Text extraction failed"
    

    
    async def format_special_content(self, message, message_type):
        """Format special content types with consistent structure"""
        special_data = {}
        
        # Always include fields for each message type to ensure consistent JSON structure
        if message_type == "poll":
            if message.poll and hasattr(message.poll, 'poll'):
                special_data["poll_question"] = self.safe_text_extract(message.poll.poll.question.text)
                special_data["poll_options"] = []
                if hasattr(message.poll.poll, 'answers'):
                    special_data["poll_options"] = [{message.poll.to_dict()["poll"]["answers"][option]["text"]["text"]:message.poll.to_dict()["results"]["results"][option]["voters"]} for option in range(len(message.poll.to_dict()["results"]["results"]))]
                special_data["poll_closed"] = getattr(message.poll.poll, 'closed', False)
                special_data["recent_voters"] = []
                if message.poll.results.recent_voters:
                    for recent_voter_id in message.poll.results.recent_voters:
                        special_data["recent_voters"].append(await self.get_user_name(recent_voter_id.user_id))
            else:
                print(f"⚠️  WARNING: Message {message.id} marked as poll but missing poll data!")
                special_data["poll_question"] = "ERROR: Missing poll data"
                special_data["poll_options"] = []
                special_data["poll_closed"] = False
                special_data["recent_voters"] = []
                
        elif message_type == "location":
            if message.geo:
                special_data["location_lat"] = getattr(message.geo, 'lat', 0.0)
                special_data["location_long"] = getattr(message.geo, 'long', 0.0)
            else:
                print(f"⚠️  WARNING: Message {message.id} marked as location but missing geo data!")
                special_data["location_lat"] = 0.0
                special_data["location_long"] = 0.0
                
        elif message_type == "contact":
            if message.contact:
                special_data["contact_phone"] = self.safe_text_extract(getattr(message.contact, 'phone_number', 'Unknown'))
                special_data["contact_first_name"] = self.safe_text_extract(getattr(message.contact, 'first_name', 'Unknown'))
                special_data["contact_last_name"] = self.safe_text_extract(getattr(message.contact, 'last_name', '')) or ""
            else:
                print(f"⚠️  WARNING: Message {message.id} marked as contact but missing contact data!")
                special_data["contact_phone"] = "ERROR: Missing contact data"
                special_data["contact_first_name"] = "Unknown"
                special_data["contact_last_name"] = ""
                
        elif message_type == "audio":
            if message.audio:
                special_data["audio_duration"] = message.audio.to_dict()["attributes"][0]["duration"]
                special_data["audio_title"] = self.safe_text_extract(message.audio.to_dict()["attributes"][0]["title"])
                special_data["audio_performer"] = self.safe_text_extract(message.audio.to_dict()["attributes"][0]["performer"])
            else:
                print(f"⚠️  WARNING: Message {message.id} marked as audio but missing audio data!")
                special_data["audio_duration"] = 0
                special_data["audio_title"] = "ERROR: Missing audio data"
                special_data["audio_performer"] = ""
                
        elif message_type == "voice_message":
            voice_duration = 0
            if message.voice:
                voice_duration = message.voice.to_dict()["attributes"][0]["duration"]
            elif message.document:
                # Check if document is actually a voice message
                mime_type = getattr(message.document, 'mime_type', '')
                if 'audio/ogg' in mime_type or 'opus' in mime_type:
                    for attr in getattr(message.document, 'attributes', []):
                        if hasattr(attr, 'duration'):
                            voice_duration = getattr(attr, 'duration', 0)
                            break
                    if voice_duration == 0:
                        print(f"⚠️  WARNING: Message {message.id} is voice message but couldn't extract duration!")
                else:
                    print(f"⚠️  WARNING: Message {message.id} marked as voice but has unexpected mime type: {mime_type}")
            else:
                print(f"⚠️  WARNING: Message {message.id} marked as voice_message but missing voice/document data!")
            
            special_data["voice_duration"] = voice_duration
            
        elif message_type == "document":
            if message.document:
                special_data["document_name"] = self.safe_text_extract(message.document.to_dict()["attributes"][0]["file_name"]) or "unnamed_file"
                special_data["document_size"] = getattr(message.document, 'size', 0)
                special_data["document_mime_type"] = self.safe_text_extract(getattr(message.document, 'mime_type', 'unknown'))
            else:
                print(f"⚠️  WARNING: Message {message.id} marked as document but missing document data!")
                special_data["document_name"] = "ERROR: Missing document data"
                special_data["document_size"] = 0
                special_data["document_mime_type"] = "unknown"
            
        # Always include basic document info if present (for any message type with attached files)
        if message.document and message_type != "document":
            special_data["attached_file_name"] = self.safe_text_extract(getattr(message.document, 'file_name', '')) or "unnamed_file"
            special_data["attached_file_size"] = getattr(message.document, 'size', 0)
            
        return special_data

    async def get_message_reactions(self, message):
        """Get all reactions for a message in the new format"""
        reactions_dict = {}
        
        if message.reactions and hasattr(message.reactions, 'results') and message.reactions.results:
            # First, get the counts from results
            for reaction in message.reactions.results:
                reaction_emoji = "unknown_reaction"
                if hasattr(reaction, 'reaction'):
                    if hasattr(reaction.reaction, 'emoticon'):
                        reaction_emoji = reaction.reaction.emoticon
                    else:
                        reaction_emoji = str(reaction.reaction)
                
                reactions_dict[reaction_emoji] = {
                    "amount_of_reactions": getattr(reaction, 'count', 0),
                    "recent_reactors": []
                }
            
            # Then, get recent reactors if available
            if hasattr(message.reactions, 'recent_reactions') and message.reactions.recent_reactions:
                for recent_reaction in message.reactions.recent_reactions:
                    try:
                        # Get the emoji
                        if hasattr(recent_reaction, 'reaction') and hasattr(recent_reaction.reaction, 'emoticon'):
                            emoji = recent_reaction.reaction.emoticon
                        else:
                            emoji = str(recent_reaction.reaction)
                        
                        # Get the user who reacted
                        if hasattr(recent_reaction, 'peer_id') and hasattr(recent_reaction.peer_id, 'user_id'):
                            user_name = await self.get_user_name(recent_reaction.peer_id.user_id)
                            
                            # Add to the reactions dict if emoji exists
                            if emoji in reactions_dict:
                                if user_name not in reactions_dict[emoji]["recent_reactors"]:
                                    reactions_dict[emoji]["recent_reactors"].append(user_name)
                            else:
                                # This shouldn't happen, but just in case
                                reactions_dict[emoji] = {
                                    "amount_of_reactions": 1,
                                    "recent_reactors": [user_name]
                                }
                    except Exception as e:
                        print(f"⚠️  WARNING: Could not parse recent reaction: {e}")
                        continue
        
        return reactions_dict

    async def parse_message(self, message):
        """Parse a message and return structured data based on its type"""
        try:
            # Get sender information
            sender_name = "unknown"
            if message.from_id:
                sender_name = await self.get_user_name(message.from_id.user_id)
            
            # Determine message type based on CONTENT, not reply status
            if message.action:
                message_type = "service_message"
            elif message.poll:
                message_type = "poll"
            elif message.geo:
                message_type = "location"
            elif message.contact:
                message_type = "contact"
            elif message.audio:
                message_type = "audio"
            elif message.voice:
                message_type = "voice_message"
            elif message.document:
                message_type = "document"
            elif message.photo:
                message_type = "image"
            elif message.video:
                message_type = "video"
            elif message.sticker:
                message_type = "sticker"
            else:
                message_type = "message"
            
            # Base message data with type first
            base_data = {
                "type": message_type,
                "message_id": getattr(message, 'id', 0),
                "from": sender_name,
                "time": self.format_datetime(getattr(message, 'date', None)),
            }
            
            # Only add message_data for message types that can have text content
            message_types_without_text = {"poll", "location", "contact", "audio", "voice_message", "document", "sticker"}
            if message_type not in message_types_without_text:
                base_data["message_data"] = self.safe_text_extract(getattr(message, 'text', None))
            
            # Add special content formatting
            special_content = await self.format_special_content(message, message_type)
            base_data.update(special_content)
            
            # Always include reply object (empty or populated)
            reply_data = {}
            if message.is_reply and message.reply_to:
                reply_data["reply_to_message_id"] = getattr(message.reply_to, 'reply_to_msg_id', 0)
                
                # Try to get the original message to find who it was sent by
                try:
                    original_msg = await message.get_reply_message()
                    if original_msg and original_msg.from_id:
                        reply_to_user = await self.get_user_name(original_msg.from_id.user_id)
                        reply_data["reply_to_user"] = reply_to_user
                    else:
                        reply_data["reply_to_user"] = "unknown"
                except Exception as e:
                    print(f"⚠️  WARNING: Message {message.id} couldn't fetch reply target: {e}")
                    reply_data["reply_to_user"] = "unknown"
            elif message.is_reply:
                print(f"⚠️  WARNING: Message {message.id} marked as reply but missing reply_to data!")
                reply_data["reply_to_message_id"] = 0
                reply_data["reply_to_user"] = "ERROR: Missing reply data"
            
            base_data["reply"] = reply_data
            
            # Add reactions in the new format
            reactions_dict = await self.get_message_reactions(message)
            base_data["reactions"] = reactions_dict
            
            # Handle service messages special case
            if message.action:
                if message.action:
                    base_data["action_type"] = str(type(message.action).__name__)
                    base_data["message_data"] = self.safe_text_extract(str(message.action))
                else:
                    print(f"⚠️  WARNING: Message {message.id} marked as service_message but missing action data!")
                    base_data["action_type"] = "ERROR: Missing action data"
                    base_data["message_data"] = "ERROR: Missing action data"
            
            # Return the message with embedded reactions
            return base_data
            
        except Exception as e:
            print(f"\n🚨 BIG WARNING: Failed to parse basic message data for message {getattr(message, 'id', 'UNKNOWN')}")
            print(f"🚨 Error: {e}")
            print(f"🚨 Message attributes: {dir(message)}")
            print("🚨 Returning minimal error structure\n")
            
            # Return minimal structure in case of complete failure
            return {
                "type": "ERROR",
                "message_id": getattr(message, 'id', 0),
                "from": "ERROR: Could not parse",
                "time": "ERROR: Could not parse",
                "message_data": f"ERROR: Parse failed - {e}",
                "reply": {},
                "reactions": {}
            }
    
    async def save_to_log(self, data, filename):
        """Save parsed data to JSON file"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                existing_data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            existing_data = []
        
        # Add new data
        if isinstance(data, list):
            existing_data.extend(data)
        else:
            existing_data.append(data)
        
        # Save back to file
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(existing_data, f, indent=2, ensure_ascii=False)

def init_argparse():
    parser = argparse.ArgumentParser()
    parser.add_argument("-g", "--group", help="Group name to analyze", type=str)
    parser.add_argument("-l", "--limit", help="Limit number of messages to process", type=int, default=100)
    args = parser.parse_args()
    return args

async def get_dialog_id_by_name(client, dialog_name):
    """This function receives a name of a dialog (a chat) and returns its dialog object"""
    async for dialog in client.iter_dialogs():
        if dialog_name == dialog.name:
            return dialog.id
    return None

async def analyze_dialog(client, dialog_id, limit=100, output_file_name="log.json"):
    """Analyze dialog and parse all messages"""
    parser = MessageParser(client)
    processed_count = 0
    
    print(f"Starting to analyze dialog... Processing up to {limit} messages")
    
    async for message in client.iter_messages(dialog_id, limit=limit):
        try:
            parsed_data = await parser.parse_message(message)
            await parser.save_to_log(parsed_data, filename=output_file_name)
            processed_count += 1
            
            if processed_count % 10 == 0:
                print(f"Processed {processed_count} messages so far...")
                
        except Exception as e:
            print(f"Error processing message {message.id}: {e}")
            continue
    
    print(f"Analysis complete! Processed {processed_count} messages.")
    print("Results saved to log.json")

async def print_chats():
    chat_names = []
    me = await client.get_me()

    async for dialog in client.iter_dialogs():
        chat_names.append(dialog.title)
    print(f"{me.username} has {len(chat_names)} chat names")
    print(f"Please pick one of them.\n Chat names: {chat_names}")
    exit()

async def main():
    args = init_argparse()

    if not args.group:
        print("Group name was not specified!")
        await print_chats()
    
    dialog_id = await get_dialog_id_by_name(client=client, dialog_name=args.group)
    if dialog_id:
        print(f"Found group: {args.group}")
        await analyze_dialog(client=client, dialog_id=dialog_id, limit=args.limit, output_file_name=f"output/{args.group}.json")
    else:
        print(f"Group '{args.group}' not found!")
        await print_chats()

if __name__ == "__main__":
    with client:
        client.loop.run_until_complete(main())