# Zichen Zheng - CIS 117 Final Project
# Vocabulary Quest: learn 10 words, take a quiz and review past results.
# Install once in Terminal: python3 -m pip install google-genai

from tkinter import *
from tkinter import simpledialog, messagebox
from google import genai
import json
import sqlite3
import os


def ask_ai(client, prompt):
    """Ask Gemini for a JSON list and return its text."""
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )
    return response.text


def open_database():
    """Create the history table next to this Python file."""
    folder = os.path.dirname(os.path.abspath(__file__))
    conn = sqlite3.connect(os.path.join(folder, "vocabulary.db"))
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY,
            language TEXT,
            topic TEXT,
            vocabulary TEXT,
            score INTEGER
        )
    """)
    conn.commit()
    return conn


def word_list(words):
    """Format the vocabulary for both the lesson and the history."""
    text = ""
    for word in words:
        text += word["word"] + " - " + word["translation"] + "\n"
        text += word["sentence"] + "\n"
        text += word["sentence_translation"] + "\n\n"
    return text


class Window:
    """The main Vocabulary Quest window."""

    def __init__(self):
        """Create the inputs, three buttons and output box."""
        self.window = Tk()
        self.window.title("Vocabulary Quest")
        self.conn = open_database()
        self.client = None

        Label(self.window, text="Enter language:").grid(row=0, column=0)
        self.language_entry = Entry(self.window, width=20)
        self.language_entry.grid(row=0, column=1)

        Label(self.window, text="Enter topic:").grid(row=1, column=0)
        self.topic_entry = Entry(self.window, width=20)
        self.topic_entry.grid(row=1, column=1)

        Button(self.window, text="Generate Vocabulary",
               command=self.handle_click).grid(row=2, column=0, pady=8)
        self.quiz_button = Button(self.window, text="Take Quiz",
                                  command=self.take_quiz, state=DISABLED)
        self.quiz_button.grid(row=2, column=1)
        Button(self.window, text="View History",
               command=self.view_history).grid(row=2, column=2)

        self.output = Text(self.window, width=68, height=22, wrap=WORD)
        self.output.grid(row=3, column=0, columnspan=3)
        self.window.mainloop()
        self.conn.close()

    def show(self, text):
        """Clear the previous output before displaying new text."""
        self.output.delete("1.0", END)
        self.output.insert(END, text)
        self.output.see("1.0")
        self.window.update_idletasks()

    def handle_click(self):
        """Read the two entries and generate ten words."""
        language = self.language_entry.get().strip()
        topic = self.topic_entry.get().strip()
        if not language or not topic:
            messagebox.showinfo("Vocabulary", "Enter a language and a topic.")
            return

        if self.client is None:
            key = simpledialog.askstring("Gemini", "Enter your API key:", show="*")
            if not key or not key.strip():
                return
            self.client = genai.Client(api_key=key.strip())

        self.quiz_button.config(state=DISABLED)
        self.show("Generating vocabulary. Please wait...")
        prompt = f"""Give me 10 different {language} words about {topic}.
        Return only a JSON list of dictionaries. Use these exact keys:
        word, translation, sentence, sentence_translation.
        Write the word and example sentence in {language}.
        Write both translations in English. Use strings for all values."""
        try:
            result = ask_ai(self.client, prompt)
            words = json.loads(result)
            if not isinstance(words, list) or len(words) != 10:
                self.show("Please generate again. Expected 10 words.")
                return
            self.show(word_list(words))
        except (ValueError, TypeError, KeyError):
            self.show("Unexpected vocabulary format. Please generate again.")
            return
        except Exception as error:
            self.client = None
            self.show("Gemini request failed. Check your key and connection. "
                      + str(getattr(error, "code", "")))
            return

        # Keep this lesson together even if the user edits the input boxes.
        self.language = language
        self.topic = topic
        self.result = result
        self.words = words
        self.quiz_button.config(state=NORMAL)

    def ask_question(self, question):
        """Wait for the user to select one option in a small window."""
        popup = Toplevel(self.window)
        popup.title("Choose one answer")
        Label(popup, text=question["question"], wraplength=450).pack(padx=15, pady=10)
        choice = StringVar(value="")
        submit = Button(popup, text="Submit Answer", state=DISABLED,
                        command=popup.destroy)

        def enable_submit():
            """Allow submission after an option is selected."""
            submit.config(state=NORMAL)

        def cancel():
            """Close an unfinished quiz without saving a partial score."""
            choice.set("")
            popup.destroy()

        for option in question["options"]:
            Radiobutton(popup, text=option, variable=choice, value=option,
                        command=enable_submit, wraplength=450).pack(anchor=W, padx=12)
        submit.pack(pady=10)
        popup.protocol("WM_DELETE_WINDOW", cancel)
        popup.grab_set()
        self.window.wait_window(popup)
        return choice.get()

    def take_quiz(self):
        """Generate five questions, check the answers and save the score."""
        quiz_prompt = f"""Create 5 multiple-choice questions based on {self.words}.
        Return only a JSON list of dictionaries with keys question, options, answer.
        Use four different strings for options. The answer must match the full
        text of exactly one option. Do not use letter labels."""
        self.show("Generating questions. Please wait...")
        try:
            quiz_result = ask_ai(self.client, quiz_prompt)
            questions = json.loads(quiz_result)
            if not isinstance(questions, list) or len(questions) != 5:
                raise ValueError
            for question in questions:
                # Gemini sometimes uses correct_answer instead of answer.
                if "answer" not in question:
                    question["answer"] = question["correct_answer"]
                options = question["options"]
                if not isinstance(question["question"], str) or not isinstance(options, list):
                    raise ValueError
                if len(options) != 4 or len(set(options)) != 4 or question["answer"] not in options:
                    raise ValueError
                for option in options:
                    if not isinstance(option, str) or not option.strip():
                        raise ValueError
        except (KeyError, ValueError, TypeError):
            self.show("Unexpected question format. Click Take Quiz to try again.")
            return
        except Exception as error:
            self.show("Gemini request failed. Try again. " + str(getattr(error, "code", "")))
            return

        score = 0
        review = ""
        for number, question in enumerate(questions, 1):
            self.show(f"Question {number} of 5")
            answer = self.ask_question(question)
            if not answer:
                self.show(word_list(self.words))
                return
            correct_answer = question["answer"]
            if answer.strip().lower() == correct_answer.strip().lower():
                score += 1
            review += question["question"] + "\n"
            review += "Your answer: " + answer + "\n"
            review += "Correct answer: " + correct_answer + "\n\n"

        self.show(f"Your score: {score} / 5\n\n" + review)
        data = (self.language, self.topic, self.result, score)
        sql = "INSERT INTO history (language, topic, vocabulary, score) VALUES (?, ?, ?, ?)"
        try:
            cursor = self.conn.cursor()
            cursor.execute(sql, data)
            self.conn.commit()
        except sqlite3.Error as error:
            self.conn.rollback()
            messagebox.showerror("Could not save score", str(error))

    def view_history(self):
        """Read saved lessons and scores, newest first."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM history ORDER BY id DESC")
        records = cursor.fetchall()
        text = ""
        for record in records:
            number, language, topic, vocabulary, score = record
            text += f"#{number}  {language} - {topic}    Score: {score}/5\n\n"
            try:
                text += word_list(json.loads(vocabulary))
            except (KeyError, ValueError, TypeError):
                text += str(vocabulary) + "\n\n"
        if not records:
            text = "No saved quizzes yet."
        self.show(text)


if __name__ == "__main__":
    main_window = Window()
