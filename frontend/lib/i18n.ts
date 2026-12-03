import type { Lang, Urgency } from "./types";

export const LANG_LABEL: Record<Lang, string> = { en: "English", hi: "हिंदी", mr: "मराठी" };
export const SPEECH_LANG: Record<Lang, string> = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" };

interface Strings {
  newComplaint: string;
  myComplaints: string;
  headline: string;
  tapToSpeak: string;
  orExample: string;
  examples: string[];
  track: string;
  greeting: string;
  placeholder: string;
  send: string;
  mic: string;
  micStop: string;
  listening: string;
  thinking: string;
  micDenied: string;
  speak: string;
  draftTitle: string;
  draftHint: string;
  category: string;
  taluka: string;
  chooseTaluka: string;
  locality: string;
  urgency: string;
  name: string;
  contact: string;
  optionalNote: string;
  confirm: string;
  submitting: string;
  aiSuggestion: string;
  confidence: string;
  registered: string;
  refNo: string;
  department: string;
  expected: string;
  humanReview: string;
  routed: string;
  simulated: string;
  trackThis: string;
  another: string;
  trackTitle: string;
  trackPlaceholder: string;
  trackBtn: string;
  refresh: string;
  status: string;
  progress: string;
  by: Record<"AI assistant" | "Officer" | "You" | "System", string>;
  confirmRes: string;
  disputeRes: string;
  disputeReason: string;
  sendDispute: string;
  awaiting: string;
  notFound: string;
  accessCode: string;
  accessCodeKeep: string;
  accessCodePlaceholder: string;
  photosTitle: string;
  photosHint: string;
  photosAdd: string;
  photosAdding: string;
  photosNone: string;
  photosFull: string;
  copy: string;
  copied: string;
  urgencyName: Record<Urgency, string>;
  statusName: Record<string, string>;
}

export const T: Record<Lang, Strings> = {
  en: {
    newComplaint: "New complaint",
    myComplaints: "My complaints",
    headline: "Tell us what is wrong.",
    tapToSpeak: "Tap the microphone and speak, or type below.",
    orExample: "Or begin with an example",
    examples: ["There is a large pothole on the main road near the market", "No water has come to our tap for three days", "The streetlight in our lane is not working"],
    track: "Track a complaint",
    greeting:
      "Hello! Tell me what the problem is and where, in Marathi, Hindi or English. You can type or use the microphone. I will prepare your complaint and you confirm it before it is submitted.",
    placeholder: "Describe the problem and the place…",
    send: "Send",
    mic: "Speak",
    micStop: "Stop",
    listening: "Listening… tap Stop when done",
    thinking: "Reading your complaint…",
    micDenied: "The microphone is not available. Please allow it in your browser, or type instead.",
    speak: "Read aloud",
    draftTitle: "Please check your complaint",
    draftHint: "Change anything that is wrong, then confirm. Nothing is submitted until you confirm.",
    category: "Type of problem",
    taluka: "Taluka",
    chooseTaluka: "Choose your taluka",
    locality: "Village / area / landmark",
    urgency: "How urgent?",
    name: "Your name",
    contact: "Phone number (for updates)",
    optionalNote: "Optional. Used only to send you updates.",
    confirm: "Confirm and submit",
    submitting: "Submitting…",
    aiSuggestion: "AI suggestion",
    confidence: "confidence",
    registered: "Your complaint is registered",
    refNo: "Reference number",
    department: "Department",
    expected: "Expected resolution by",
    humanReview: "An officer will review this personally. It will not be closed automatically.",
    routed: "It has been sent to the department.",
    simulated: "Message sent to you (simulated in this demo)",
    trackThis: "Track this complaint",
    another: "File another complaint",
    trackTitle: "Track your complaint",
    trackPlaceholder: "Reference number, e.g. LS-2026-000001",
    trackBtn: "Track",
    refresh: "Refresh",
    status: "Status",
    progress: "Progress",
    by: { "AI assistant": "AI assistant", Officer: "Officer", You: "You", System: "System" },
    confirmRes: "Yes, it is solved",
    disputeRes: "No, it is not solved",
    disputeReason: "What is still wrong?",
    sendDispute: "Reopen my complaint",
    awaiting: "The department says this is solved. Is it?",
    notFound: "We could not find a complaint with that reference number and access code.",
    accessCode: "Access code",
    accessCodeKeep: "Keep this code safe. You need it, with the reference number, to track or respond to this complaint. We cannot show it again.",
    accessCodePlaceholder: "6 characters",
    photosTitle: "Photos",
    photosHint: "Add a photo of the problem. It helps the officer see what you see. Location data is removed from your photo.",
    photosAdd: "Add a photo",
    photosAdding: "Adding…",
    photosNone: "No photos yet",
    photosFull: "You have added the maximum number of photos.",
    copy: "Copy",
    copied: "Copied",
    urgencyName: { LOW: "Low", MEDIUM: "Medium", HIGH: "High", CRITICAL: "Critical" },
    statusName: {
      SUBMITTED: "Submitted",
      ROUTED: "Sent to department",
      HUMAN_REVIEW: "With an officer for review",
      IN_PROGRESS: "Work in progress",
      RESOLVED_PENDING_CONFIRMATION: "Waiting for your confirmation",
      CLOSED: "Closed",
      REOPENED: "Reopened",
      REJECTED: "Not taken forward",
    },
  },
  hi: {
    newComplaint: "नई शिकायत",
    myComplaints: "मेरी शिकायतें",
    headline: "बताइए, क्या समस्या है।",
    tapToSpeak: "माइक दबाकर बोलिए, या नीचे लिखिए।",
    orExample: "या किसी उदाहरण से शुरू करें",
    examples: ["बाज़ार के पास मुख्य सड़क पर बड़ा गड्ढा है", "तीन दिन से हमारे नल में पानी नहीं आया", "हमारी गली की स्ट्रीट लाइट बंद है"],
    track: "शिकायत ट्रैक करें",
    greeting:
      "नमस्ते! बताइए समस्या क्या है और कहाँ है, मराठी, हिंदी या अंग्रेज़ी में। आप टाइप कर सकते हैं या माइक्रोफ़ोन इस्तेमाल कर सकते हैं। मैं आपकी शिकायत तैयार करूँगा और जमा करने से पहले आप उसकी पुष्टि करेंगे।",
    placeholder: "समस्या और जगह बताइए…",
    send: "भेजें",
    mic: "बोलें",
    micStop: "रुकें",
    listening: "सुन रहा हूँ… पूरा होने पर 'रुकें' दबाएँ",
    thinking: "आपकी शिकायत पढ़ रहा हूँ…",
    micDenied: "माइक्रोफ़ोन उपलब्ध नहीं है। कृपया ब्राउज़र में अनुमति दें, या टाइप करें।",
    speak: "पढ़कर सुनाएँ",
    draftTitle: "कृपया अपनी शिकायत जांचें",
    draftHint: "जो गलत है उसे बदलें, फिर पुष्टि करें। पुष्टि से पहले कुछ भी जमा नहीं होता।",
    category: "समस्या का प्रकार",
    taluka: "तालुका",
    chooseTaluka: "अपना तालुका चुनें",
    locality: "गाँव / क्षेत्र / पहचान स्थान",
    urgency: "कितना जरूरी?",
    name: "आपका नाम",
    contact: "फ़ोन नंबर (अपडेट के लिए)",
    optionalNote: "वैकल्पिक। केवल आपको अपडेट भेजने के लिए।",
    confirm: "पुष्टि करें और जमा करें",
    submitting: "जमा हो रहा है…",
    aiSuggestion: "AI का सुझाव",
    confidence: "भरोसा",
    registered: "आपकी शिकायत दर्ज हो गई है",
    refNo: "संदर्भ क्रमांक",
    department: "विभाग",
    expected: "अपेक्षित समाधान तिथि",
    humanReview: "एक अधिकारी इसकी व्यक्तिगत समीक्षा करेंगे। यह अपने आप बंद नहीं होगी।",
    routed: "इसे विभाग को भेज दिया गया है।",
    simulated: "आपको भेजा गया संदेश (इस डेमो में नकली)",
    trackThis: "इस शिकायत को ट्रैक करें",
    another: "दूसरी शिकायत दर्ज करें",
    trackTitle: "अपनी शिकायत ट्रैक करें",
    trackPlaceholder: "संदर्भ क्रमांक, जैसे LS-2026-000001",
    trackBtn: "ट्रैक करें",
    refresh: "ताज़ा करें",
    status: "स्थिति",
    progress: "प्रगति",
    by: { "AI assistant": "AI सहायक", Officer: "अधिकारी", You: "आप", System: "सिस्टम" },
    confirmRes: "हाँ, समाधान हो गया",
    disputeRes: "नहीं, समाधान नहीं हुआ",
    disputeReason: "अब भी क्या गलत है?",
    sendDispute: "मेरी शिकायत फिर से खोलें",
    awaiting: "विभाग का कहना है कि यह हल हो गया। क्या यह सही है?",
    notFound: "इस संदर्भ क्रमांक और एक्सेस कोड वाली कोई शिकायत नहीं मिली।",
    accessCode: "एक्सेस कोड",
    accessCodeKeep: "इस कोड को संभालकर रखें। इस शिकायत को ट्रैक करने या उस पर जवाब देने के लिए संदर्भ क्रमांक के साथ इसकी जरूरत होगी। इसे दोबारा नहीं दिखाया जाएगा।",
    accessCodePlaceholder: "6 अक्षर",
    photosTitle: "फ़ोटो",
    photosHint: "समस्या की एक फ़ोटो जोड़ें। इससे अधिकारी वही देख पाते हैं जो आप देख रहे हैं। फ़ोटो से लोकेशन की जानकारी हटा दी जाती है।",
    photosAdd: "फ़ोटो जोड़ें",
    photosAdding: "जोड़ रहे हैं…",
    photosNone: "अभी कोई फ़ोटो नहीं",
    photosFull: "आप अधिकतम फ़ोटो जोड़ चुके हैं।",
    copy: "कॉपी करें",
    copied: "कॉपी हो गया",
    urgencyName: { LOW: "कम", MEDIUM: "मध्यम", HIGH: "ज़्यादा", CRITICAL: "अत्यंत ज़रूरी" },
    statusName: {
      SUBMITTED: "जमा की गई",
      ROUTED: "विभाग को भेजी गई",
      HUMAN_REVIEW: "अधिकारी की समीक्षा में",
      IN_PROGRESS: "काम जारी है",
      RESOLVED_PENDING_CONFIRMATION: "आपकी पुष्टि का इंतज़ार",
      CLOSED: "बंद",
      REOPENED: "फिर से खोली गई",
      REJECTED: "आगे नहीं बढ़ाई गई",
    },
  },
  mr: {
    newComplaint: "नवीन तक्रार",
    myComplaints: "माझ्या तक्रारी",
    headline: "सांगा, काय समस्या आहे.",
    tapToSpeak: "मायक्रोफोन दाबून बोला, किंवा खाली लिहा.",
    orExample: "किंवा एखाद्या उदाहरणाने सुरू करा",
    examples: ["बाजाराजवळ मुख्य रस्त्यावर मोठा खड्डा आहे", "तीन दिवसांपासून आमच्या नळाला पाणी आले नाही", "आमच्या गल्लीतील पथदिवा बंद आहे"],
    track: "तक्रार ट्रॅक करा",
    greeting:
      "नमस्कार! समस्या काय आहे आणि कुठे आहे ते मराठी, हिंदी किंवा इंग्रजीत सांगा. तुम्ही टाइप करू शकता किंवा मायक्रोफोन वापरू शकता. मी तुमची तक्रार तयार करतो आणि सादर करण्यापूर्वी तुम्ही ती तपासून पुष्टी करता.",
    placeholder: "समस्या आणि ठिकाण सांगा…",
    send: "पाठवा",
    mic: "बोला",
    micStop: "थांबा",
    listening: "ऐकत आहे… झाल्यावर 'थांबा' दाबा",
    thinking: "तुमची तक्रार वाचत आहे…",
    micDenied: "मायक्रोफोन उपलब्ध नाही. कृपया ब्राउझरमध्ये परवानगी द्या, किंवा टाइप करा.",
    speak: "वाचून दाखवा",
    draftTitle: "कृपया तुमची तक्रार तपासा",
    draftHint: "चुकीचे असेल ते बदला, मग पुष्टी करा. पुष्टी करेपर्यंत काहीही सादर होत नाही.",
    category: "समस्येचा प्रकार",
    taluka: "तालुका",
    chooseTaluka: "तुमचा तालुका निवडा",
    locality: "गाव / परिसर / खूण",
    urgency: "किती तातडीचे?",
    name: "तुमचे नाव",
    contact: "फोन नंबर (अपडेटसाठी)",
    optionalNote: "ऐच्छिक. फक्त तुम्हाला अपडेट पाठवण्यासाठी.",
    confirm: "पुष्टी करा आणि सादर करा",
    submitting: "सादर होत आहे…",
    aiSuggestion: "AI चे सुचवणे",
    confidence: "खात्री",
    registered: "तुमची तक्रार नोंदवली गेली आहे",
    refNo: "संदर्भ क्रमांक",
    department: "विभाग",
    expected: "अपेक्षित निराकरण तारीख",
    humanReview: "एक अधिकारी ती वैयक्तिकरित्या पाहतील. ती आपोआप बंद होणार नाही.",
    routed: "ती विभागाकडे पाठवली आहे.",
    simulated: "तुम्हाला पाठवलेला संदेश (या डेमोमध्ये नकली)",
    trackThis: "ही तक्रार ट्रॅक करा",
    another: "दुसरी तक्रार नोंदवा",
    trackTitle: "तुमची तक्रार ट्रॅक करा",
    trackPlaceholder: "संदर्भ क्रमांक, उदा. LS-2026-000001",
    trackBtn: "ट्रॅक करा",
    refresh: "ताजे करा",
    status: "स्थिती",
    progress: "प्रगती",
    by: { "AI assistant": "AI सहाय्यक", Officer: "अधिकारी", You: "तुम्ही", System: "सिस्टम" },
    confirmRes: "होय, प्रश्न सुटला",
    disputeRes: "नाही, प्रश्न सुटला नाही",
    disputeReason: "अजूनही काय चुकीचे आहे?",
    sendDispute: "माझी तक्रार पुन्हा उघडा",
    awaiting: "विभागाचे म्हणणे आहे की हे सुटले. खरे आहे का?",
    notFound: "या संदर्भ क्रमांकाची आणि ॲक्सेस कोडची तक्रार सापडली नाही.",
    accessCode: "ॲक्सेस कोड",
    accessCodeKeep: "हा कोड जपून ठेवा. ही तक्रार ट्रॅक करण्यासाठी किंवा तिला उत्तर देण्यासाठी संदर्भ क्रमांकासोबत तो लागेल. तो पुन्हा दाखवला जाणार नाही.",
    accessCodePlaceholder: "६ अक्षरे",
    photosTitle: "फोटो",
    photosHint: "समस्येचा एक फोटो जोडा. त्यामुळे अधिकाऱ्याला तुम्ही जे पाहता ते दिसते. फोटोमधून लोकेशनची माहिती काढून टाकली जाते.",
    photosAdd: "फोटो जोडा",
    photosAdding: "जोडत आहे…",
    photosNone: "अजून फोटो नाहीत",
    photosFull: "तुम्ही जास्तीत जास्त फोटो जोडले आहेत.",
    copy: "कॉपी करा",
    copied: "कॉपी झाले",
    urgencyName: { LOW: "कमी", MEDIUM: "मध्यम", HIGH: "जास्त", CRITICAL: "अत्यंत तातडीचे" },
    statusName: {
      SUBMITTED: "सादर केली",
      ROUTED: "विभागाकडे पाठवली",
      HUMAN_REVIEW: "अधिकाऱ्यांच्या पुनरावलोकनात",
      IN_PROGRESS: "काम सुरू आहे",
      RESOLVED_PENDING_CONFIRMATION: "तुमच्या पुष्टीची प्रतीक्षा",
      CLOSED: "बंद",
      REOPENED: "पुन्हा उघडली",
      REJECTED: "पुढे नेली नाही",
    },
  },
};
