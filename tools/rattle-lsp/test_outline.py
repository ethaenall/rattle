# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path

from outline import analyze


class OutlineTests(unittest.TestCase):
    def check_ranges(self, text):
        items = analyze(text)
        previous = -1
        for item in items:
            self.assertLess(previous, item.start)
            self.assertLessEqual(item.start, item.name_start)
            self.assertLess(item.name_start, item.name_end)
            self.assertLessEqual(item.name_end, item.end)
            self.assertLessEqual(item.end, len(text))
            self.assertEqual(text[item.name_start:item.name_end], item.name)
            self.assertTrue(text[item.start:item.end].startswith(item.signature))
            previous = item.start
        return items

    def test_chunk_example_excludes_closure_contracts(self):
        path = Path(__file__).resolve().parents[2] / "rattle/examples/chunks/src/lib.rt"
        first, between, last = self.check_ranges(path.read_text(encoding="utf-8"))
        self.assertEqual([first.name, between.name, last.name], ["each_chunk", "between", "number_rows"])
        self.assertIn("requires is_ready", first.signature)
        self.assertIn("panics_only_if", first.signature)
        self.assertTrue(first.doc.startswith("Calls `work`"))
        self.assertNotIn("thread::join", between.signature)
        self.assertEqual(last.signature.count("ensures"), 1)

    def test_contract_lexing_and_unicode_offsets(self):
        text = """// 🦀
ghost { from demo use value };
/// First line
/// Second line
#[total]
pub(crate) const fn read<'a>(x: &'a str)
  requires* some {
    {- {- } -} } -}
    -- } fn hidden() {}
    record { field = «}»; other = "}"; byte = b'}' }
  }
  ensures done { result ≡ tt }
{ prove! { λ _. «}» }; }
fn next() {}""".replace("\n", "\r\n")
        read, next_item = self.check_ranges(text)
        self.assertEqual(read.name, "read")
        self.assertEqual(read.doc, "First line\nSecond line")
        self.assertEqual(read.signature, text[text.index("pub(crate)"):text.index("{ prove!")].rstrip())
        self.assertEqual(next_item.name, "next")

    def test_foreign_block_and_starred_clauses(self):
        text = '''unsafe extern "Rattle" {
            pub type Held;
            pub safe fn allocate() ensures* { ready };
            pub unsafe fn grow() ghost prefix: { Prefix } requires* { enough prefix };
        }
        asm fn start() for "cpu" { machine_code [ ret ] };'''
        held, alloc, grow, start = self.check_ranges(text)
        self.assertEqual(held.kind, "type")
        self.assertEqual(alloc.signature, "pub safe fn allocate() ensures* { ready }")
        self.assertIn("requires* { enough prefix }", grow.signature)
        self.assertEqual(text[grow.end - 1], ";")
        self.assertTrue(start.signature.endswith("{ machine_code [ ret ] }"))

    def test_macro_bodies_literals_and_nested_comments(self):
        source = r'''/* fn a() { /* } */ fn b() {} */
        macro_rules! define { () => { fn generated() {} } }
        define! { fn made_up() {} }
        const HELP: &str = br##" " fn fake() {} "##;
        fn holder<'a>() {
            let text = "\"} fn hidden() {";
            let ch = '}';
            let byte = b'{';
        }
        pub fn r#type() {}'''
        self.assertEqual([(x.kind, x.name) for x in self.check_ranges(source)],
                         [("macro", "define"), ("const", "HELP"),
                          ("fn", "holder"), ("fn", "r#type")])

    def test_modules_trait_methods_and_implementation(self):
        source = """mod inner {
            pub struct S(u32);
            pub trait T {
                type Value;
                fn f(&self) -> Self::Value ensures { result ≡ 0 };
            }
            impl T for S {
                type Value = u32;
                fn f(&self) -> Self::Value { 0 }
            }
            static mut CACHE: [u8; 8] = [0; 8];
        }"""
        self.assertEqual([x.name for x in self.check_ranges(source)],
                         ["inner", "S", "T", "Value", "f", "Value", "f", "CACHE"])

    def test_partial_edits(self):
        source = 'fn good() {}\nfn growing(x: u32) requires { x ≡ 1 } { let y = r#"body"#; }'
        for end in range(len('fn good() {}'), len(source) + 1):
            with self.subTest(end=end):
                items = self.check_ranges(source[:end])
                self.assertEqual(items[0].signature, "fn good()")
        self.assertEqual(analyze("/* /* fn hidden() {} */"), [])
        self.assertEqual(analyze("#![test]\n///"), [])

    def test_deep_braces_without_recursion(self):
        text = "fn outer() {" + "{" * 5000 + "}" * 5000 + "} fn next() {}"
        self.assertEqual([x.name for x in self.check_ranges(text)], ["outer", "next"])


if __name__ == "__main__":
    unittest.main()
