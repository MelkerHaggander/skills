"""Course script of examples/python-functions.html. Build it with: python3 tools/build_examples.py"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "study" / "scripts"))
from author import Course, Figure, code, example, run  # noqa: E402

WORK, OUT = sys.argv[1:3]

c = Course(
    "python-functions", "Python functions: from def to return",
    subject="Writing and using small functions in Python 3", language="en", mode="exam", level="beginner",
    policy="open_research", style="stepwise", detail="balanced", visual="when_helpful",
    contexts=["everyday life", "work"],
    scope="Define functions, give them values through parameters, return results and build small functions on top of "
          "each other.",
    out_of_scope="Default values, `*args` and `**kwargs`, lambda, recursion and scope rules.",
    prerequisites="You can use variables, arithmetic, `if` and `print()`.",
    resources="Python 3.10 or newer. IDLE or any other editor is enough.",
    code_language="python", work_dir=WORK)

PSF = "Python Software Foundation"
c.source("src_tut", "The Python Tutorial, 4.8 Defining Functions", by=PSF, version="3.15", accessed="2026-12-22",
         url="https://docs.python.org/3/tutorial/controlflow.html", locator="4.8 Defining Functions",
         note="def, calls, return and None.")
c.source("src_faq", "Programming FAQ, What is the difference between arguments and parameters?", by=PSF,
         version="3.15", accessed="2026-12-22", url="https://docs.python.org/3/faq/programming.html",
         locator="What is the difference between arguments and parameters?", note="The two terms.")
c.source("src_ref", "The Python Language Reference, 7.6 The return statement", by=PSF, version="3.15",
         accessed="2026-12-22", url="https://docs.python.org/3/reference/simple_stmts.html",
         locator="7.6 The return statement", note="return ends the call.")

c.objective("o_call", "Define and call functions", outcome="Writes a function with parameters and calls it.",
            criteria=["Defines a function with two parameters.", "Calls it with matching arguments."])
c.objective("o_return", "Return results", outcome="Returns a value and uses it in the rest of the program.",
            criteria=["Uses return for the result.", "Stores the result or calculates with it."], prereq="o_call")
c.objective("o_combine", "Combine functions", outcome="Splits a problem into small functions that use each other.",
            criteria=["Gives each function one job.", "Uses one function's result in another."], prereq="o_return")

c.limitation("The examples were run with Python 3.11, 3.12 and 3.13. The documentation pages describe Python 3.15.")

m = c.module("Small functions that work together", objectives=["o_call", "o_return", "o_combine"],
             summary="Name a piece of code, send values in, get a result back and combine the pieces.")

# ---------------------------------------------------------------- theory

s1 = m.section("def and the call", objectives="o_call", sources="src_tut", body="""
A **function** is a named piece of code. You write it once and run it by name whenever you need it.

1. **Define.** `def` starts the definition. Then come a name, parentheses and a colon. The indented lines below are
   the **body**.
2. **Call.** The name followed by parentheses runs the body.

Python reads the file from the top. When it reaches `def` it only stores the function. Nothing in the body runs until
the call. When the body ends, the program continues after the call.
""", examples=[example("""
def reminder():
    print("Water the plants")

print("Monday")
reminder()
print("Thursday")
reminder()
""", expect="Monday\nWater the plants\nThursday\nWater the plants") + """

The first printed line is `Monday`, although `print("Water the plants")` stands higher up. The definition came first,
but it only stored the function. Each `reminder()` then runs the body once."""],
    mistakes=["Writing `reminder` without parentheses. That only names the function. The body does not run, and Python "
              "gives no error."])
KNOCK = 'def knock():\n    print("Knock")\n\nprint("Start")\nknock()\nknock()'
assert run(KNOCK) == "Start\nKnock\nKnock"
s1.choice(f"What does this program print?\n\n{code(KNOCK)}", right="`Start`, `Knock`, `Knock`",
          wrong=["`Knock`, `Start`, `Knock`, `Knock`", "`Start`, `Knock`", "`Start` and nothing more"],
          solution="The definition prints nothing, so `Start` comes first. Each call then prints `Knock`. A `Knock` "
                   "before `Start` would mean that the definition runs the body. A single `Knock` would mean that a "
                   "function can only run once. `Start` alone would mean that `knock()` does not run anything.")

NEEDS = run("def area(width, height):\n    print(width * height)\n\narea(3)").split("\n")[-1]
LINE = "def show_cost(item, price, amount):\n    total = price * amount\n    print(item, total)\n\n"
SWAPPED = run(LINE + 'show_cost(12, "Pens", 3)')
s2 = m.section("Parameters: values going in", objectives="o_call", sources=["src_tut", "src_faq"], body=f"""
Most functions need something to work with.

| Word | Where it stands | Example |
| --- | --- | --- |
| **Parameter** | a name in the definition | `def area(width, height):` |
| **Argument** | a value in the call | `area(3, 4)` |

The first argument goes to the first parameter, the second to the second. Inside the function a parameter works like
any variable, and it gets a new value in every call.

The number of arguments must match. `area(3)` stops with a message that names what is missing:

{code(NEEDS, "text")}
""", examples=[example(LINE + 'show_cost("Pens", 12, 3)\nshow_cost("Folders", 25, 2)',
                       expect="Pens 36\nFolders 50") + """

In the first call `item` is `"Pens"`, `price` is 12 and `amount` is 3. In the second call the same three names get new
values. The body did not change, only what was sent in."""],
    mistakes=[f'Mixing up the order. `show_cost(12, "Pens", 3)` gives no error here. It prints `{SWAPPED}`, because '
              "12 landed in `item` and the word in `price`. Python follows the order, not what you meant."])
GAP = "def gap(high, low):\n    print(high - low)\n\ngap(3, 10)"
assert run(GAP) == "-7"
s2.number(f"What does this program print?\n\n{code(GAP)}", -7, instructions="Answer with a whole number.",
          solution="`high` gets 3 and `low` gets 10, so the result is 3 minus 10. The answer 7 comes from sorting the "
                   "values by the names of the parameters. Only the order in the call counts.")

fig = Figure(720, 170, "The way of a value through a call",
             "The call area(3, 4) sends 3 and 4 into the function. return sends 12 back, and 12 is stored in size.")
fig.box(20, 34, 230, 70, "size = area(3, 4)", color="blue", mono=True)
fig.box(440, 34, 260, 70, ["def area(width, height):", "return width * height"], color="green", mono=True, size=14)
fig.arrow(250, 52, 438, 52)
fig.arrow(440, 86, 252, 86)
fig.text(345, 38, "3 and 4 go in", size=15, anchor="middle")
fig.text(345, 110, "12 comes back", size=15, anchor="middle")
fig.text(20, 148, "The call is replaced by the returned value: size becomes 12.", size=15)
c.figure("fig_call", fig, sources="src_tut", alt="Two boxes. An arrow from the call to the function carries 3 and 4. An "
         "arrow back carries 12.", caption="Arguments go in, the returned value comes back.")
NONE = "def with_tax(price):\n    print(price * 1.25)\n\nlunch = with_tax(80)\nprint(lunch)"
assert run(NONE) == "100.0\nNone"
s3 = m.section("return: a result coming out", objectives="o_return", sources=["src_tut", "src_ref"], figures="fig_call",
               body="""
`print` shows a value to the person at the screen. `return` hands a value back to the program, at the place of the
call.

| Question | `print(total)` | `return total` |
| --- | --- | --- |
| Who gets the value? | the person at the screen | the line that made the call |
| Can the program use it afterwards? | no | yes |
| Does the call end there? | no | yes |

A function that ends without `return` still hands something back: the special value `None`.
""", examples=[example("""
def with_tax(price):
    return price * 1.25

lunch = with_tax(80)
coffee = with_tax(24)
print(lunch + coffee)
""", expect="130.0") + """

`with_tax(80)` is replaced by its result, so `lunch` becomes 100.0. In the same way `coffee` becomes 30.0. Because the
results came back, the program can add them. The function itself shows nothing on the screen."""],
    mistakes=["Printing inside the function and then using the call as if it had a result. With `print` in place of "
              "`return`, `lunch` becomes `None`, and `lunch + coffee` stops with a `TypeError`."])
TWICE = "def double(x):\n    print(x * 2)\n\nresult = double(5)\nprint(result)"
assert run(TWICE) == "10\nNone"
s3.choice(f"This program prints two lines. Which?\n\n{code(TWICE)}", right="`10` and then `None`",
          wrong=["`10` and then `10`", "`None` and then `10`", "`10` and then `5`"],
          solution="The call prints `10`. The function has no `return`, so `result` becomes `None`, and that is the "
                   "second line. `10` twice would need `return x * 2` as well. `None` first would mean that the last "
                   "line runs before the call. `5` is the argument, and nobody stored it in `result`.")

s4 = m.section("Functions that use each other", objectives="o_combine", sources="src_ref", body="""
Small functions are easier to read, test and reuse than one long one. Two patterns take you far.

**1. Return early.** A function can have several `return` lines. The first one that is reached ends the call, so the
lines below it do not run.

**2. Let functions call functions.** A call can stand wherever a value can: in a calculation, in a condition or as an
argument to another call. Python works out the inner call first.
""", examples=[example("""
def shipping(total):
    if total >= 500:
        return 0
    return 49

def to_pay(price, amount):
    total = price * amount
    return total + shipping(total)

print(to_pay(100, 2))
print(to_pay(100, 6))
""", expect="249\n600") + """

For 2 items the total is 200. The condition in `shipping` is false, so 49 comes back and is added. For 6 items the
total is 600. Now `return 0` is reached, the call ends there, and nothing is added. Each function has one job, so a new
shipping rule changes one function only."""],
    mistakes=["Calling `shipping()` without an argument inside `to_pay`. A function does not know which value you have in "
              "mind. Send it in the parentheses."])
NEST = "def half(x):\n    return x / 2\n\ndef add_three(x):\n    return x + 3\n\nprint(half(add_three(7)))"
assert run(NEST) == "5.0"
s4.number(f"Which number does this program print?\n\n{code(NEST)}", 5, instructions="Answer with a number.",
          solution="The inner call comes first: `add_three(7)` is 10. Then `half(10)` is 5. The answer 6.5 comes from "
                   "halving first and adding afterwards.")

# ---------------------------------------------------------------- teach-back

m.teach_back("Explain what Python does when it reads a definition, and what it does at the call.", sections=s1)
m.teach_back("Explain the difference between a parameter and an argument with an example of your own.", sections=s2)
m.teach_back("Compare `print` and `return`. When do you need which?", sections=s3)
m.teach_back("Explain in which order `f(g(2))` is worked out, and why small functions help.", sections=s4)

# ---------------------------------------------------------------- exercises

TICKET = """
def ticket_price(people):
    price = 120 * people
    if people >= 10:
        return price * 0.8
    return price

print(ticket_price(4))
print(ticket_price(10))
"""
assert run(TICKET) == "480\n960.0"
m.code("A ticket costs 120. Groups of 10 people or more get 20 % off the whole price. Write `ticket_price(people)` that "
       "returns the price, and print it for 4 and for 10 people.", objectives=["o_call", "o_return"],
       hint="Work out the full price first. Then decide whether it changes.",
       solution=f"One possible answer:\n\n{code(TICKET)}\n\nIt prints `480` and `960.0`. The typical slip is `>` in "
                "place of `>=`: then a group of exactly 10 pays the full price. Unsure why the second "
                "`return` needs no `else`? Go back to *Functions that use each other*.",
       rubric=[("Works out the price", "One of the two cases gives the wrong price.",
                "Both a small and a large group get the right price.", "Sizes just below and above the limit are tested too."),
               ("Hands the result back", "The function shows the price itself, or the calls do not match its parameters.",
                "The function returns the price and the program prints it.",
                "The returned prices are also used in a further calculation.")])
WEEK = """
def to_hours(minutes):
    return minutes / 60

def weekly_hours(sessions, minutes):
    return to_hours(sessions * minutes)

print(weekly_hours(3, 40))
"""
assert run(WEEK) == "2.0"
m.code("Choose something you work out often, such as a budget, a recipe or a training week. Write two functions where one "
       "uses the result of the other. Print one result that you can check by hand.", objectives="o_combine",
       solution=f"One possible answer, about training:\n\n{code(WEEK)}\n\nIt prints `2.0`: 3 sessions of 40 minutes are "
                "120 minutes. The typical slip is two functions that never meet. Look for the place where one "
                "function calls the other.",
       rubric=[("One job each", "One function does everything, or a name does not say what the function does.",
                "Each function has one job and a name that says it.",
                "One of the functions is reused for a second question."),
               ("Works together", "The functions run, but neither uses the other's result.",
                "One function uses what the other returns, and the printed result agrees with a check by hand.",
                "A second input is checked by hand too.")])

# ---------------------------------------------------------------- exam

e = m.exam("Reading and writing functions")
e.choice("Which line starts a function with two parameters?", right="`def pay(hours, rate):`",
         wrong=["`pay(hours, rate):`", "`def pay(hours rate):`", "`def pay: hours, rate`"], objectives="o_call",
         solution="A definition needs `def`, a name, the parameters in parentheses with commas between them, and a colon. "
                  "Without `def` the line looks like a call. `hours rate` lacks the comma. The version "
                  "without parentheses is not valid Python either.")
SCORE = "def points(wins, draws):\n    return wins * 3 + draws\n\nprint(points(2, 4))"
assert run(SCORE) == "10"
e.number(f"What does this program print?\n\n{code(SCORE)}", 10, instructions="Answer with a whole number.",
         objectives=["o_call", "o_return"],
         solution="`wins` is 2 and `draws` is 4, so the result is 2 × 3 + 4. The answer 14 comes from swapping the two "
                  "arguments.")
e.choice("`side = square(6)` should give `side` the value 36. Which body does `def square(x):` need?",
         right="`return x * x`", wrong=["`print(x * x)`", "`x * x`", "`side = x * x`"], objectives="o_return",
         solution="Only `return` hands the value back to the line with the call. `print(x * x)` shows 36, but `side` "
                  "becomes `None`. `x * x` alone is worked out and thrown away. `side = x * x` makes a variable inside "
                  "the function and returns nothing.")
FROST = ('def label(temp):\n    if temp < 0:\n        return "frost"\n    if temp < 15:\n        return "cool"\n'
         '    return "warm"\n\nprint(label(-4))')
assert run(FROST) == "frost"
e.choice(f"What does this program print?\n\n{code(FROST)}", right="`frost`",
         wrong=["`cool`", "`warm`", "`frost` and then `cool`"], objectives=["o_return", "o_combine"],
         solution="-4 is below 0, so `return \"frost\"` is reached and the call ends. -4 is also below 15, but that "
                  "condition is never tested, so `cool` does not appear, alone or as a second line. `warm` would need "
                  "both conditions to be false.")
CHAIN = "def add_one(n):\n    return n + 1\n\ndef triple(n):\n    return n * 3\n\nprint(add_one(triple(add_one(2))))"
assert run(CHAIN) == "10"
e.number(f"What does this program print?\n\n{code(CHAIN)}", 10, instructions="Answer with a whole number.",
         objectives="o_combine",
         solution="Work from the inside: `add_one(2)` is 3, `triple(3)` is 9 and `add_one(9)` is 10. The answer 12 comes "
                  "from adding both ones before multiplying.")
FARE = "def fare(age):\n    if age < 18:\n        return 20\n    return 35\n\nprint(fare(12))\nprint(fare(40))"
assert run(FARE) == "20\n35"
e.code("A bus ticket costs 20 for people under 18 and 35 for everyone else. Write `fare(age)` that returns the price, and "
       "print it for two ages.", objectives=["o_call", "o_return"],
       solution=f"One possible answer:\n\n{code(FARE)}\n\nThe typical slip is `<=`: then an 18-year-old pays 20.",
       rubric=[("Returns the right price", "The price is shown inside the function, or one group gets the wrong price.",
                "Both groups get the right price as a returned value.", "The age at the limit is tested as well.")])

sys.exit(not c.build(f"{OUT}/python-functions.html"))
