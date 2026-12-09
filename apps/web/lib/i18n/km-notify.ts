// Khmer for the "Tell me when done" notifications page and API responses.
export const KM_NOTIFY: Record<string, string> = {
  Notifications: "ការជូនដំណឹង",
  "Choose how to hear when a training finishes or fails.":
    "ជ្រើសរើសរបៀបទទួលដំណឹង ពេលការបង្វឹកបញ្ចប់ ឬបរាជ័យ។",
  "Notification channel": "ឆានែលជូនដំណឹង",
  "Where should we message you?": "តើយើងគួរផ្ញើសារទៅអ្នកតាមណា?",
  Off: "បិទ",
  "Don't send notifications": "កុំផ្ញើការជូនដំណឹង",
  Discord: "Discord",
  "Post in a Discord channel": "ផ្ញើទៅកាន់ឆានែល Discord",
  Telegram: "Telegram",
  "Send a Telegram message": "ផ្ញើសារតាម Telegram",
  Webhook: "Webhook",
  "Send to any https:// address": "ផ្ញើទៅអាសយដ្ឋាន https:// ណាមួយ",
  "In Discord: Server settings → Integrations → Webhooks → New webhook → Copy URL":
    "នៅក្នុង Discord៖ ការកំណត់ម៉ាស៊ីនមេ → Integrations → Webhooks → New webhook → ចម្លង URL",
  "Start a chat with your team's Telegram bot, then paste your chat ID below.":
    "ចាប់ផ្តើមជជែកជាមួយ Telegram bot របស់ក្រុមអ្នក រួចបិទភ្ជាប់ chat ID របស់អ្នកខាងក្រោម។",
  "Paste any https:// address that accepts a JSON POST request.":
    "បិទភ្ជាប់អាសយដ្ឋាន https:// ណាមួយដែលទទួលសំណើ JSON POST។",
  "Your admin has not added a Telegram bot token in Settings yet.":
    "អ្នកគ្រប់គ្រងរបស់អ្នកមិនទាន់បានបន្ថែម Telegram bot token នៅក្នុងការកំណត់នៅឡើយទេ។",
  "Discord webhook URL": "URL របស់ Discord webhook",
  "Telegram chat ID": "Telegram chat ID",
  "Webhook URL": "URL របស់ Webhook",
  "When it finishes": "ពេលវាបញ្ចប់",
  "Send a message when your trained model is ready.":
    "ផ្ញើសារ ពេលម៉ូដែលដែលបានបង្វឹករបស់អ្នករួចរាល់។",
  "When it fails": "ពេលវាបរាជ័យ",
  "Send a message if a training stops with an error.":
    "ផ្ញើសារ ប្រសិនបើការបង្វឹកឈប់ដោយមានកំហុស។",
  "Notification settings could not be loaded. Please try again.":
    "មិនអាចផ្ទុកការកំណត់ការជូនដំណឹងបានទេ។ សូមព្យាយាមម្តងទៀត។",
  // Plain sentences from the notifications API
  "Pick a notification channel first.": "សូមជ្រើសរើសឆានែលជូនដំណឹងជាមុនសិន។",
  "Enter your Telegram chat ID first.": "សូមបញ្ចូល Telegram chat ID របស់អ្នកជាមុនសិន។",
  "Paste a webhook URL first.": "សូមបិទភ្ជាប់ URL របស់ webhook ជាមុនសិន។",
  "Test message sent. Check your Discord channel.": "បានផ្ញើសារសាកល្បងហើយ។ សូមពិនិត្យឆានែល Discord របស់អ្នក។",
  "Test message sent. Check your Telegram chat.": "បានផ្ញើសារសាកល្បងហើយ។ សូមពិនិត្យការជជែក Telegram របស់អ្នក។",
  "Test message sent. Your webhook accepted it.": "បានផ្ញើសារសាកល្បងហើយ។ Webhook របស់អ្នកបានទទួលវា។",
  "Only https:// web addresses are allowed.": "អនុញ្ញាតតែអាសយដ្ឋានគេហទំព័រ https:// ប៉ុណ្ណោះ។",
  "That doesn't look like a valid https:// web address.": "នេះមិនមែនជាអាសយដ្ឋាន https:// ត្រឹមត្រូវទេ។",
  "This address points to a private or local network and cannot be used.":
    "អាសយដ្ឋាននេះចង្អុលទៅបណ្តាញឯកជន ឬក្នុងមូលដ្ឋាន ហើយមិនអាចប្រើបានទេ។",
  "Telegram is not set up yet. Ask your admin to add a Telegram bot token in Settings.":
    "Telegram មិនទាន់បានរៀបចំនៅឡើយទេ។ សូមឱ្យអ្នកគ្រប់គ្រងបន្ថែម Telegram bot token នៅក្នុងការកំណត់។",
  // Admin Telegram settings card
  "Telegram bot token": "សោ Telegram bot",
  "In Telegram, talk to @BotFather, send /newbot, copy the token":
    "នៅក្នុង Telegram សូមជជែកជាមួយ @BotFather ផ្ញើ /newbot រួចចម្លងសោ",
  "Lets your team receive training alerts on Telegram. You can add this later.":
    "អនុញ្ញាតឱ្យក្រុមអ្នកទទួលការជូនដំណឹងអំពីការបង្វឹកតាម Telegram។ អ្នកអាចបន្ថែមពេលក្រោយ។",
};
