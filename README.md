# RAG על תיעוד של כלי Agentic Coding

סוכן RAG שקורא את קובצי ה־`md` שנוצרים על ידי כלי Agentic Coding (**Kiro**, **Claude Code**, **GitHub Copilot**), מאגד אותם לשכבת ידע אחת, ועונה על שאלות לגביהם.

## ארכיטקטורה

### הכנת הנתונים
- **`prepare.py`**: טעינת קובצי md משלושה כלים, הוספת metadata של הכלי, חיתוך לחתיכות (SentenceSplitter), יצירת Embeddings עם Cohere (`embed-english-v3.0`) ושמירה ב־Pinecone.
- **`extract.py`**: חילוץ מידע מובנה בעזרת LLM וסכמת Pydantic: **החלטות** (decisions), **כללים** (rules) ו**אזהרות** (warnings). התוצאה נשמרת ב־`items.json`, ולכל פריט מצורפים הכלי, הקובץ והתאריך שממנו הוא הגיע.

### מענה על שאלות (`agent.py`)
Workflow מבוסס אירועים (Event-Driven) של LlamaIndex:

```mermaid
flowchart LR
    S([StartEvent]) --> V[validate]
    V -- empty input --> X1([StopEvent: Please type a question])
    V -- QueryEvent --> R{route}
    R -- StructuredEvent --> SQ[structured: LLM builds query, runs it on items.json, LLM answers]
    SQ --> E1([StopEvent])
    R -- SemanticEvent --> RT[retrieve from Pinecone]
    RT -- no results --> X2([StopEvent: No results])
    RT -- RetrievedEvent --> F[filter: similarity cutoff 0.2]
    F -- nothing left --> X3([StopEvent: No relevant context])
    F -- FilteredEvent --> SY[synthesize + sources + low-confidence check]
    SY --> E2([StopEvent])
```

- **validate**: דוחה קלט ריק.
- **route**: ה־LLM מחליט בין חיפוש סמנטי לבין שליפה מהנתונים המובנים.
  - שליפה מובנית משמשת לבקשות של רשימה מלאה, לשאלות על ההנחיה "העדכנית", ולשאלות מבוססות זמן.
- **filter**: מסנן חתיכות עם ציון דמיון נמוך מ־0.2. אם לא נשאר כלום, ה־LLM לא נקרא בכלל.
- **synthesize**: מנסח תשובה עם מקורות, ומוסיף אזהרת "ביטחון נמוך" כשהציון הגבוה ביותר נמוך מ־0.3.

תרשים אינטראקטיבי נמצא בקובץ `workflow.html`, שנוצר אוטומטית עם `draw_workflow.py`.

## סטאק טכנולוגי
LlamaIndex (Workflows, Node Parsers, Response Synthesizer, Structured Extraction), Cohere (Embeddings ו־LLM `command-a`), Pinecone, Gradio.

## התקנה
```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
יוצרים קובץ `.env`:
```
COHERE_API_KEY=...
PINECONE_API_KEY=...
```
קובצי ה-md של פרויקט הדמה (Claude Code ו-Copilot) נמצאים בתיקייה `todo-app-docs`, וקובצי Kiro בתיקייה `kiro-steering`.

## הרצה
```bash
python create_index.py   # once: creates the Pinecone index (1024 dims, cosine)
python prepare.py        # indexes the md files (safe to re-run, clears old vectors)
python extract.py        # builds items.json
python agent.py          # open http://127.0.0.1:7860
```

## דוגמאות לשאלות
| שאלה | מסלול |
|---|---|
| How is the project folder structured? | semantic |
| What is the primary color of the UI? | semantic |
| List all the warnings in the project | structured |
| What is the latest guideline about RTL? | structured |
| Which decisions were made in the last week? | structured |
| What is the capital of France? | "No relevant context found" / "I do not know" |

השאלות באנגלית כי מודל ה־Embedding מותאם לאנגלית, וגם קובצי התיעוד כתובים באנגלית.

## דיון: תכנון ה-Workflow

**איך חילקתי ל-Steps?** כל Step אחראי על פעולה אחת שיכולה להיכשל או להוביל להחלטה: ולידציה, ניתוב, שליפה, סינון וניסוח. ככה כל נקודת כשל מסתיימת ב-StopEvent עם הודעה ברורה, בלי לבזבז קריאות מיותרות.

**האם כל Step חייב לקרוא ל-LLM?** לא. `validate`, `retrieve` ו-`filter` הם לוגיקה רגילה וזולה. ה-LLM נקרא רק ב-`route`, ב-`synthesize` ובמסלול ה-`structured`. בזכות זה, כשהסינון זורק את כל החתיכות, לא נשלחת שום קריאה ל-LLM.

**האם נדרש State?** לא במקרה הזה. כל ריצה היא שאלה אחת, וכל המידע שצעד צריך עובר אליו ב-Event. State היה נדרש אם הייתה היסטוריית שיחה, או ניסיונות חוזרים (למשל לספור כמה פעמים כבר ניסינו חיפוש מזווית אחרת).

**מה ב-Event ומה ב-State?** ב-Event: מה שהצעד הבא צריך כדי לעבוד, כלומר השאלה וה-Nodes. ב-State: מידע שמשותף לאורך כל הריצה ולא שייך לצעד מסוים, כמו היסטוריה, מונים או הגדרות משתמש.


## מגבלות ותובנות
- **ה־Retriever תמיד מחזיר משהו.** גם על שאלה לא רלוונטית הוא מחזיר את החתיכות הכי קרובות. לכן היה צורך בסף דמיון (Postprocessing) וב־Prompt שמחייב לענות רק מתוך ההקשר.
- **הסף תלוי בנתונים.** עם קבצי Kiro בלבד, סף של 0.2 סינן את כל החתיכות בשאלה לא רלוונטית. אחרי הוספת הקבצים של Claude Code ו־Copilot, חתיכה אחת עברה את הסף, ואזהרת "ביטחון נמוך" זיהתה אותה. שינוי קטן בנתונים שינה את ההתנהגות.
- **סתירות מאותו יום.** ב־`CLAUDE.md` כתוב "UI must be RTL", ובקובץ של Copilot כתוב "English uses LTR". שני הקבצים נכתבו באותו יום, והתאריך נשמר ברמת יום בלבד, ולכן הסוכן לא יכול לדעת איזה מהם עדכני יותר. שדרוג אפשרי: לשמור תאריך ושעה מלאים, ולזהות סתירות במפורש.
- **חיפוש סמנטי לא יודע לעבוד עם רשימות ותאריכים.** לפני הוספת ה־Router, השאלה "list all warnings" החזירה "אין אזהרות", ו"last week" לא החזירה כלום. המסלול המובנה פתר את שתי הבעיות.
- **חיתוך לפי גודל** עלול להפריד סעיף מהכותרת שלו. `MarkdownNodeParser` הוא שיפור אפשרי.
- **Cohere ופלט מובנה.** חילוץ בשיטת function calling נכשל על רשימות מקוננות, ולכן השתמשתי ב־`LLMTextCompletionProgram` (JSON כטקסט + ולידציה עם Pydantic) גם לחילוץ וגם לניתוב.
