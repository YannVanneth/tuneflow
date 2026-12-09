// Khmer for the UI, keyed by the English text. A key missing here shows in English (never blank, never the key name).
import { KM_ASSISTANT } from "./km-assistant";
import { KM_AUTOPILOT } from "./km-autopilot";
import { KM_BUILDS } from "./km-builds";
import { KM_CANVAS } from "./km-canvas";
import { KM_COMPARE } from "./km-compare";
import { KM_NEW_RUN } from "./km-new-run";
import { KM_NOTIFY } from "./km-notify";
import { KM_PLAYGROUND } from "./km-playground";
import { KM_PROJECTS } from "./km-projects";
import { KM_REVIEW } from "./km-review";
import { KM_RUNS } from "./km-runs";

export const KM: Record<string, string> = {
  ...KM_RUNS,
  ...KM_NEW_RUN,
  ...KM_BUILDS,
  ...KM_REVIEW,
  ...KM_CANVAS,
  ...KM_COMPARE,
  ...KM_PROJECTS,
  ...KM_AUTOPILOT,
  ...KM_ASSISTANT,
  ...KM_NOTIFY,
  ...KM_PLAYGROUND,
  Settings: "ការកំណត់",
  Projects: "គម្រោង",
  Runs: "ការបង្វឹក",
  Team: "ក្រុម",
  Admin: "អ្នកគ្រប់គ្រង",
  "Sign in": "ចូល",
  "Sign out": "ចាកចេញ",
  Save: "រក្សាទុក",
  Cancel: "បោះបង់",
  Close: "បិទ",
  Dismiss: "បិទ",
  Test: "សាកល្បង",
  "Choose…": "ជ្រើសរើស…",
  "Your AI, trained your way": "AI របស់អ្នក បង្វឹកតាមរបៀបរបស់អ្នក",
  "Teach an AI model with your own examples — no code, no setup headaches.":
    "បង្រៀនម៉ូដែល AI ដោយប្រើឧទាហរណ៍របស់អ្នកផ្ទាល់ — គ្មានកូដ គ្មានការរៀបចំស្មុគស្មាញ។",

  // Login and setup wizard
  "Sign in to {name}": "ចូលទៅកាន់ {name}",
  "Enter your email and password.": "សូមបញ្ចូលអ៊ីមែល និងពាក្យសម្ងាត់របស់អ្នក។",
  "Signing in did not work. Please try again.": "ការចូលមិនបានសម្រេច។ សូមព្យាយាមម្តងទៀត។",
  "Forgot your password? Ask your admin to set a new one.": "ភ្លេចពាក្យសម្ងាត់? សូមឱ្យអ្នកគ្រប់គ្រងកំណត់ថ្មីឱ្យ។",
  Setup: "ការរៀបចំ",
  "Setup steps": "ជំហានរៀបចំ",
  optional: "មិនបង្ខំ",
  "Step {n} of {total}": "ជំហាន {n} នៃ {total}",
  "Admin account": "គណនីអ្នកគ្រប់គ្រង",
  "Public address": "អាសយដ្ឋានសាធារណៈ",
  "AI provider": "អ្នកផ្តល់សេវា AI",
  "Team defaults": "លំនាំដើមរបស់ក្រុម",
  Done: "រួចរាល់",
  "Create the admin account": "បង្កើតគណនីអ្នកគ្រប់គ្រង",
  "You will look after this space: invite your team, set budgets and connect services.":
    "អ្នកនឹងមើលថែកន្លែងនេះ៖ អញ្ជើញក្រុម កំណត់ថវិកា និងភ្ជាប់សេវាផ្សេងៗ។",
  "The rented training computers need a way to reach this app over the internet.":
    "កុំព្យូទ័រជួលសម្រាប់បង្វឹក ត្រូវការផ្លូវមកដល់កម្មវិធីនេះតាមអ៊ីនធឺណិត។",
  "Vast.ai rents out the powerful computers that do the training, by the hour. Needed before the first training; you can add it later.":
    "Vast.ai ជួលកុំព្យូទ័រខ្លាំងៗ ដែលធ្វើការបង្វឹក គិតជាម៉ោង។ ត្រូវការមុនការបង្វឹកលើកដំបូង អ្នកអាចបន្ថែមពេលក្រោយ។",
  "An AI service helps turn your documents into practice examples for your model. You can add it later.":
    "សេវា AI ជួយបំប្លែងឯកសាររបស់អ្នកទៅជាឧទាហរណ៍សម្រាប់បង្វឹកម៉ូដែល។ អ្នកអាចបន្ថែមពេលក្រោយ។",
  "Skip for now": "រំលងសិន",
  "Lets people save finished models to their own Google Drive. You can do this later.":
    "អនុញ្ញាតឱ្យមនុស្សរក្សាទុកម៉ូដែលដែលបានបញ្ចប់ទៅ Google Drive ផ្ទាល់ខ្លួន។ អ្នកអាចធ្វើពេលក្រោយ។",
  "Lets people publish finished models on Hugging Face. You can do this later.":
    "អនុញ្ញាតឱ្យមនុស្សផ្សាយម៉ូដែលដែលបានបញ្ចប់នៅលើ Hugging Face។ អ្នកអាចធ្វើពេលក្រោយ។",
  "Spending limits that keep costs safe. Each person's budget can be changed later.":
    "ដែនកំណត់ការចំណាយ ដើម្បីការពារថ្លៃដើម។ ថវិការបស់ម្នាក់ៗអាចប្តូរពេលក្រោយ។",
  "Create account": "បង្កើតគណនី",
  "At least 8 characters.": "យ៉ាងតិច ៨ តួអក្សរ។",
  "Use at least 8 characters.": "សូមប្រើយ៉ាងតិច ៨ តួអក្សរ។",
  "Enter a valid email address, for example name@example.com.": "សូមបញ្ចូលអ៊ីមែលត្រឹមត្រូវ ឧទាហរណ៍ name@example.com។",
  "Creating the account did not work. Please try again.": "ការបង្កើតគណនីមិនបានសម្រេច។ សូមព្យាយាមម្តងទៀត។",
  "Something went wrong. Please try again.": "មានបញ្ហាអ្វីមួយ។ សូមព្យាយាមម្តងទៀត។",
  "Save & continue": "រក្សាទុក ហើយបន្ត",
  Skip: "រំលង",
  "Saved.": "បានរក្សាទុក។",
  "Saving did not work. Please try again.": "ការរក្សាទុកមិនបានសម្រេច។ សូមព្យាយាមម្តងទៀត។",
  "Fill this in to continue.": "សូមបំពេញចំណុចនេះ ដើម្បីបន្ត។",
  "Already saved. Leave this blank to keep it, or paste a new one.": "បានរក្សាទុករួចហើយ។ ទុកទទេដើម្បីរក្សាវា ឬបិទភ្ជាប់ថ្មី។",
  "Advanced settings": "ការកំណត់កម្រិតខ្ពស់",
  "The test could not run. Please try again.": "មិនអាចសាកល្បងបានទេ។ សូមព្យាយាមម្តងទៀត។",
  "Redirect address": "អាសយដ្ឋានបញ្ជូនបន្ត",
  Copy: "ចម្លង",
  Copied: "បានចម្លង",
  "Open console.cloud.google.com and create a project (any name).": "បើក console.cloud.google.com ហើយបង្កើតគម្រោងមួយ (ឈ្មោះអ្វីក៏បាន)។",
  "Turn on the Google Drive API for that project.": "បើក Google Drive API សម្រាប់គម្រោងនោះ។",
  "Under Credentials, create an OAuth client ID of type “Web application”.": "នៅក្នុង Credentials បង្កើត OAuth client ID ប្រភេទ “Web application”។",
  "Paste the redirect address shown above into “Authorised redirect URIs” and save.": "បិទភ្ជាប់អាសយដ្ឋានបញ្ជូនបន្តខាងលើទៅក្នុង “Authorised redirect URIs” ហើយរក្សាទុក។",
  "Copy the Client ID and Client secret Google shows you into the boxes above.": "ចម្លង Client ID និង Client secret ដែល Google បង្ហាញ ទៅក្នុងប្រអប់ខាងលើ។",
  "Your team space is ready": "កន្លែងធ្វើការរបស់ក្រុមអ្នករួចរាល់ហើយ",
  "You can change any of these settings later in Admin → Settings, and invite your team from Admin → Team.":
    "អ្នកអាចប្តូរការកំណត់ទាំងនេះពេលក្រោយនៅ អ្នកគ្រប់គ្រង → ការកំណត់ ហើយអញ្ជើញក្រុមនៅ អ្នកគ្រប់គ្រង → ក្រុម។",
  "Go to my workspace": "ទៅកាន់កន្លែងធ្វើការរបស់ខ្ញុំ",

  // App shell, admin settings, team and the setup banner
  Main: "មាតិកាចម្បង",
  Home: "ទំព័រដើម",
  Member: "សមាជិក",
  "Collapse sidebar": "បង្រួមរបារចំហៀង",
  "Expand sidebar": "ពង្រីករបារចំហៀង",
  "Open menu": "បើកម៉ឺនុយ",
  "Connect Vast.ai to start training": "ភ្ជាប់ Vast.ai ដើម្បីចាប់ផ្តើមបង្វឹក",
  "Connect an AI provider to create training examples": "ភ្ជាប់អ្នកផ្តល់សេវា AI ដើម្បីបង្កើតឧទាហរណ៍បង្វឹក",
  "Open settings": "បើកការកំណត់",
  "Ask your admin to connect it.": "សូមឱ្យអ្នកគ្រប់គ្រងភ្ជាប់វា។",
  "Each project teaches an AI model one job, using your own examples.": "គម្រោងនីមួយៗបង្រៀនម៉ូដែល AI ឱ្យធ្វើការងារមួយ ដោយប្រើឧទាហរណ៍របស់អ្នក។",
  "Your first AI project starts here": "គម្រោង AI ដំបូងរបស់អ្នកចាប់ផ្តើមនៅទីនេះ",
  "Soon you will pick what the AI should learn, add your examples and press Start. We will tell you the cost before anything is spent.":
    "មិនយូរទៀត អ្នកនឹងជ្រើសរើសអ្វីដែល AI គួររៀន បន្ថែមឧទាហរណ៍ ហើយចុចចាប់ផ្តើម។ យើងនឹងប្រាប់តម្លៃមុនពេលចំណាយអ្វីទាំងអស់។",
  "Every training your team starts shows up here, with its cost.": "ការបង្វឹកនីមួយៗដែលក្រុមអ្នកចាប់ផ្តើម បង្ហាញនៅទីនេះ ជាមួយតម្លៃរបស់វា។",
  "No trainings yet": "មិនទាន់មានការបង្វឹកនៅឡើយទេ",
  "When someone starts training a project, you can follow it here.": "ពេលមាននរណាម្នាក់ចាប់ផ្តើមបង្វឹកគម្រោង អ្នកអាចតាមដានវានៅទីនេះ។",
  "Connections and spending limits for your whole team. Keys are stored encrypted and never shown again.":
    "ការតភ្ជាប់ និងដែនកំណត់ចំណាយសម្រាប់ក្រុមទាំងមូល។ សោត្រូវបានរក្សាទុកដោយអ៊ិនគ្រីប ហើយមិនបង្ហាញម្តងទៀតទេ។",
  "Settings could not be loaded. Please try again.": "មិនអាចផ្ទុកការកំណត់បានទេ។ សូមព្យាយាមម្តងទៀត។",
  Connected: "បានភ្ជាប់",
  "Not set up": "មិនទាន់រៀបចំ",
  "Backup key": "សោបម្រុងទុក",
  "Download backup key": "ទាញយកសោបម្រុងទុក",
  "This file unlocks every saved key. Keep it somewhere safe and private. If this server is lost, you need it together with the database to get your keys back; without it you will have to paste them again.":
    "ឯកសារនេះដោះសោគ្រប់សោដែលបានរក្សាទុក។ សូមរក្សាវាទុកនៅកន្លែងសុវត្ថិភាព និងឯកជន។ បើម៉ាស៊ីនមេនេះបាត់ អ្នកត្រូវការវាជាមួយមូលដ្ឋានទិន្នន័យ ដើម្បីយកសោមកវិញ។ បើគ្មានវា អ្នកត្រូវបិទភ្ជាប់សោម្តងទៀត។",
  "Everyone who can sign in, and how much each person may spend per month.": "អ្នកដែលអាចចូលបាន និងចំនួនដែលម្នាក់ៗអាចចំណាយក្នុងមួយខែ។",
  "Add member": "បន្ថែមសមាជិក",
  "Add a team member": "បន្ថែមសមាជិកក្រុម",
  Name: "ឈ្មោះ",
  Email: "អ៊ីមែល",
  Role: "តួនាទី",
  "Monthly budget": "ថវិកាប្រចាំខែ",
  Actions: "សកម្មភាព",
  you: "អ្នក",
  Edit: "កែ",
  Remove: "ដកចេញ",
  "Edit {name}": "កែ {name}",
  "Remove {name}?": "ដក {name} ចេញ?",
  "They will no longer be able to sign in. Their finished work stays with the team.": "គាត់នឹងមិនអាចចូលបានទៀតទេ។ ការងារដែលបានបញ្ចប់នៅតែជារបស់ក្រុម។",
  "Admins can change settings and manage the team.": "អ្នកគ្រប់គ្រងអាចប្តូរការកំណត់ និងគ្រប់គ្រងក្រុម។",
  "Share it with them privately. At least 8 characters.": "ចែករំលែកវាជាមួយគាត់ដោយឯកជន។ យ៉ាងតិច ៨ តួអក្សរ។",
  "Leave blank to use the team default.": "ទុកទទេ ដើម្បីប្រើលំនាំដើមរបស់ក្រុម។",
  "The password needs at least 8 characters.": "ពាក្យសម្ងាត់ត្រូវមានយ៉ាងតិច ៨ តួអក្សរ។",
  "Adding this person did not work. Please try again.": "ការបន្ថែមមនុស្សនេះមិនបានសម្រេច។ សូមព្យាយាមម្តងទៀត។",
  "Enter a budget of 0 or more.": "សូមបញ្ចូលថវិកា ០ ឬច្រើនជាងនេះ។",
  "Removing this person did not work. Please try again.": "ការដកមនុស្សនេះចេញមិនបានសម្រេច។ សូមព្យាយាមម្តងទៀត។",
  "The team list could not be loaded.": "មិនអាចផ្ទុកបញ្ជីក្រុមបានទេ។",
  "No one here yet": "មិនទាន់មាននរណាម្នាក់នៅទីនេះទេ",
  "Add your first team member.": "បន្ថែមសមាជិកក្រុមដំបូងរបស់អ្នក។",
  "Member added.": "បានបន្ថែមសមាជិក។",
  "Removed.": "បានដកចេញ។",

  // Home dashboard, lists that scale (search), team
  Trainings: "ការបង្វឹក",
  "Pick up where you left off, or start something new.": "បន្តពីកន្លែងដែលអ្នកបានឈប់ ឬចាប់ផ្តើមអ្វីថ្មី។",
  "Continue where you left off": "បន្តពីកន្លែងដែលអ្នកបានឈប់",
  "Latest project": "គម្រោងចុងក្រោយ",
  "Latest training": "ការបង្វឹកចុងក្រោយ",
  "Recent projects": "គម្រោងថ្មីៗ",
  "See all": "មើលទាំងអស់",
  "Start your first project": "ចាប់ផ្តើមគម្រោងដំបូងរបស់អ្នក",
  "A project teaches an AI model one job, using your own examples. Pick a goal and every step is set up for you. You see the price in dollars before anything is spent.":
    "គម្រោងមួយបង្រៀនម៉ូដែល AI ឱ្យធ្វើការងារមួយ ដោយប្រើឧទាហរណ៍របស់អ្នកផ្ទាល់។ ជ្រើសរើសគោលដៅ ហើយជំហាននីមួយៗត្រូវបានរៀបចំសម្រាប់អ្នក។ អ្នកឃើញតម្លៃជាដុល្លារ មុនពេលចំណាយអ្វីទាំងអស់។",
  "Search projects": "ស្វែងរកគម្រោង",
  "No projects match your search.": "គ្មានគម្រោងណាត្រូវនឹងការស្វែងរករបស់អ្នកទេ។",
  "by {name}": "ដោយ {name}",
  "Search the team": "ស្វែងរកក្នុងក្រុម",
  "No one matches your search.": "គ្មាននរណាម្នាក់ត្រូវនឹងការស្វែងរករបស់អ្នកទេ។",
  "Clear search": "សម្អាតការស្វែងរក",
  "Back to the project": "ត្រឡប់ទៅគម្រោងវិញ",
};
