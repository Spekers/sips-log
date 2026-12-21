#!/usr/bin/env python3

import os, subprocess

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))

ninja_rules = """
builddir = out/

rule compress-optipng
  command = optipng -quiet -o7 -strip all -clobber $in -out $out

rule compress-pngcrush
  command = pngcrush -s -reduce -brute -rem alla -rem text $in $out

rule compress-jpg
  command = cp $in $out && jpegoptim --quiet --strip-all $out

rule compress-svgo
  command = svgo --quiet --multipass --config=svgo.config.cjs -i $in -o $out

rule make-webp-png
  command = cwebp -quiet -z 9 $in -o $out

rule make-webp-jpg
  command = cwebp -quiet -q 50 $in -o $out

rule minify-html
  command = html-minifier $
              --collapse-boolean-attributes $
              --collapse-whitespace $
              --minify-css true $
              --minify-js true $
              --remove-comments $
              --remove-empty-attributes $
              --remove-optional-tags $
              --remove-redundant-attributes $
              --sort-attributes $
              --sort-class-name $
              --output $out $
              $in

rule minify-js
  command = terser --compress --mangle -- $in > $out

rule minify-js-toplevel
  command = terser --compress --mangle --toplevel -- $in > $out

rule minify-css
  command = minify $in > $out

rule copy-file
  command = mkdir -p `dirname $out` && cp $in $out

rule make-markdown-file
  command = mkdir -p `dirname $out` && ./bin/build/strip-front-matter.sh "$in" > "$out"

rule assemble-post
  command = ./bin/build/assemble-post.sh $in $out

rule assemble-404
  command = ./bin/build/assemble-404.sh $out

rule assemble-journal-atom
  command = ./bin/build/assemble-journal-atom.sh $in $out

rule assemble-home
  command = ./bin/build/assemble-home.sh $in $out

rule assemble-mix
  command = ./bin/build/assemble-mix.sh $in $out

rule assemble-mixes
  command = ./bin/build/assemble-mixes.sh $in $out

rule assemble-newsletter
  command = ./bin/build/assemble-newsletter.sh $in $out

rule assemble-newsletters
  command = ./bin/build/assemble-newsletters.sh $in $out

rule assemble-about
  command = ./bin/build/assemble-about.sh $out

rule assemble-sitemap
  command = ./bin/build/assemble-sitemap.sh $in $out

# Phony target with no inputs: always out of date, so anything depending on it
# is rebuilt every run (used for the sitemap, whose lastmod comes from git).
build always-rebuild: phony
"""

fifo_name = 'build.ninja'
# A build killed by a signal (e.g. SIGTERM/SIGHUP when the terminal closes)
# skips the `finally` below and leaves the FIFO behind; clear it first.
if os.path.lexists(fifo_name):
    os.remove(fifo_name)
os.mkfifo(fifo_name)

try:
    process = subprocess.Popen(['ninja'])
    with open(fifo_name, 'w') as build_ninja:
        build_ninja.write(ninja_rules)

        for root, _, files in os.walk("static"):
            for filename in files:
                in_file = os.path.join(root, filename)
                out_file = os.path.join(root[7:], filename)
                out_file_webp = os.path.splitext(out_file)[0]+'.webp'
                if filename.endswith("png"):
                    build_ninja.write(f"build out/tmp/{out_file}.optipng: compress-optipng {in_file}\n")
                    build_ninja.write(f"build out/tmp/{out_file}: compress-pngcrush out/tmp/{out_file}.optipng\n")
                    build_ninja.write(f"build out/tmp/{out_file_webp}: make-webp-png out/tmp/{out_file}\n")
                    build_ninja.write(f"build out/site/{out_file}: copy-file out/tmp/{out_file}\n")
                    build_ninja.write(f"build out/site/{out_file_webp}: copy-file out/tmp/{out_file_webp}\n")
                elif filename.endswith("jpg") or filename.endswith("jpeg"):
                    build_ninja.write(f"build out/tmp/{out_file}: compress-jpg {in_file}\n")
                    build_ninja.write(f"build out/tmp/{out_file_webp}: make-webp-jpg out/tmp/{out_file}\n")
                    build_ninja.write(f"build out/site/{out_file}: copy-file out/tmp/{out_file}\n")
                    build_ninja.write(f"build out/site/{out_file_webp}: copy-file out/tmp/{out_file_webp}\n")
                elif filename.endswith("svg"):
                    build_ninja.write(f"build out/tmp/{out_file}: compress-svgo {in_file}\n")
                    build_ninja.write(f"build out/site/{out_file}: copy-file out/tmp/{out_file}\n")
                else:
                    build_ninja.write(f"build out/site/{out_file}: copy-file {in_file}\n")

        for js_file in ["sideline", "titleresize", "instantpage", "comments", "koi", "newsletter", "pile", "mix"]:
            build_ninja.write(f"build out/tmp/{js_file}.min.js: minify-js parts/{js_file}.js\n")
            build_ninja.write(f"build out/site/{js_file}.min.js: copy-file out/tmp/{js_file}.min.js\n")

        build_ninja.write("build out/tmp/notebook.min.css: minify-css parts/notebook.css\n")
        build_ninja.write("build out/site/notebook.min.css: copy-file out/tmp/notebook.min.css\n")
        build_ninja.write("build out/tmp/comments.min.css: minify-css parts/comments.css\n")
        build_ninja.write("build out/site/comments.min.css: copy-file out/tmp/comments.min.css\n")
        build_ninja.write("build out/tmp/newsletter.min.css: minify-css parts/newsletter.css\n")
        build_ninja.write("build out/site/newsletter.min.css: copy-file out/tmp/newsletter.min.css\n")
        build_ninja.write("build out/tmp/about.min.css: minify-css parts/about.css\n")
        build_ninja.write("build out/site/about.min.css: copy-file out/tmp/about.min.css\n")

        for style_file in os.listdir("parts/customstyles/"):
            entry_name = style_file.rsplit(".", 1)[0]
            build_ninja.write(f"build out/tmp/{entry_name}/custom.css: minify-css parts/customstyles/{style_file}\n")

        entry_files = sorted(os.listdir("entries"), reverse=True)
        for entry in entry_files:
            out_file = entry.split("-", 1)[1].split(".")[0]
            custom_css_file = f"out/tmp/{out_file}/custom.css" if os.path.isfile(f"parts/customstyles/{out_file}.css") else ""
            build_ninja.write(f"build out/tmp/{out_file}/index.html: assemble-post entries/{entry} | bin/build/assemble-post.sh bin/build/process-markdown.sh bin/build/rewrite-imgs.sh bin/build/process-html.sh bin/build/fix-sidenote-spacing.sh bin/build/vars.sh parts/template.html parts/return_home.html parts/sidenote_script.html parts/changelog.html {custom_css_file}\n")
            build_ninja.write(f"build out/tmp/{out_file}/index.min.html: minify-html out/tmp/{out_file}/index.html\n")
            build_ninja.write(f"build out/site/{out_file}/index.html: copy-file out/tmp/{out_file}/index.min.html\n")
            build_ninja.write(f"build out/site/{out_file}/{out_file}.md: make-markdown-file entries/{entry}\n")

        build_ninja.write(f"build out/tmp/journal/index.html out/tmp/atom.xml: assemble-journal-atom entries/{' entries/'.join(entry_files)} | bin/build/assemble-journal-atom.sh bin/build/get-entry-title.sh bin/build/vars.sh parts/template.html parts/journal.html parts/atom.xml\n")
        build_ninja.write("build out/site/atom.xml: copy-file out/tmp/atom.xml\n")
        build_ninja.write("build out/tmp/journal/index.min.html: minify-html out/tmp/journal/index.html\n")
        build_ninja.write("build out/site/journal/index.html: copy-file out/tmp/journal/index.min.html\n")

        mix_files = sorted(os.listdir("mixes"), reverse=True) if os.path.isdir("mixes") else []
        mix_files = [m for m in mix_files if m.endswith(".md")]
        for mix in mix_files:
            mix_slug = mix.split("-", 1)[1].split(".")[0]
            build_ninja.write(f"build out/tmp/mixes/{mix_slug}/index.html: assemble-mix mixes/{mix} | bin/build/assemble-mix.sh bin/build/strip-front-matter.sh bin/build/vars.sh parts/template.html parts/mix.html\n")
            build_ninja.write(f"build out/tmp/mixes/{mix_slug}/index.min.html: minify-html out/tmp/mixes/{mix_slug}/index.html\n")
            build_ninja.write(f"build out/site/mixes/{mix_slug}/index.html: copy-file out/tmp/mixes/{mix_slug}/index.min.html\n")

        if mix_files:
            build_ninja.write(f"build out/tmp/mixes/index.html: assemble-mixes mixes/{' mixes/'.join(mix_files)} | bin/build/assemble-mixes.sh bin/build/vars.sh parts/template.html parts/mixes.html\n")
            build_ninja.write("build out/tmp/mixes/index.min.html: minify-html out/tmp/mixes/index.html\n")
            build_ninja.write("build out/site/mixes/index.html: copy-file out/tmp/mixes/index.min.html\n")

        letter_files = sorted(os.listdir("newsletters"), reverse=True) if os.path.isdir("newsletters") else []
        letter_files = [l for l in letter_files if l.endswith(".md")]
        for letter in letter_files:
            letter_slug = letter.split("-", 1)[1].split(".")[0]
            build_ninja.write(f"build out/tmp/newsletters/{letter_slug}/index.html: assemble-newsletter newsletters/{letter} | bin/build/assemble-newsletter.sh bin/build/strip-front-matter.sh bin/build/vars.sh parts/template.html parts/newsletter.html\n")
            build_ninja.write(f"build out/tmp/newsletters/{letter_slug}/index.min.html: minify-html out/tmp/newsletters/{letter_slug}/index.html\n")
            build_ninja.write(f"build out/site/newsletters/{letter_slug}/index.html: copy-file out/tmp/newsletters/{letter_slug}/index.min.html\n")
            build_ninja.write(f"build out/site/newsletters/{letter_slug}/{letter_slug}.md: make-markdown-file newsletters/{letter}\n")

        if letter_files:
            build_ninja.write(f"build out/tmp/newsletters/index.html: assemble-newsletters newsletters/{' newsletters/'.join(letter_files)} | bin/build/assemble-newsletters.sh bin/build/vars.sh parts/template.html parts/newsletters.html\n")
            build_ninja.write("build out/tmp/newsletters/index.min.html: minify-html out/tmp/newsletters/index.html\n")
            build_ninja.write("build out/site/newsletters/index.html: copy-file out/tmp/newsletters/index.min.html\n")

        latest_entry = entry_files[0]
        latest_mix = mix_files[0]
        latest_letter = letter_files[0] if letter_files else ""
        home_inputs = f"entries/{latest_entry} mixes/{latest_mix}"
        if latest_letter:
            home_inputs += f" newsletters/{latest_letter}"
        build_ninja.write(f"build out/tmp/index.html: assemble-home {home_inputs} | bin/build/assemble-home.sh bin/build/get-entry-title.sh bin/build/vars.sh parts/template.html parts/index.html\n")
        build_ninja.write("build out/tmp/index.min.html: minify-html out/tmp/index.html\n")
        build_ninja.write("build out/site/index.html: copy-file out/tmp/index.min.html\n")

        build_ninja.write("build out/tmp/404.html: assemble-404 | bin/build/assemble-404.sh bin/build/vars.sh parts/template.html parts/404.html\n")
        build_ninja.write("build out/tmp/404.min.html: minify-html out/tmp/404.html\n")
        build_ninja.write("build out/site/404.html: copy-file out/tmp/404.min.html\n")

        build_ninja.write("build out/tmp/about/index.html: assemble-about | bin/build/assemble-about.sh bin/build/vars.sh parts/template.html parts/about.html\n")
        build_ninja.write("build out/tmp/about/index.min.html: minify-html out/tmp/about/index.html\n")
        build_ninja.write("build out/site/about/index.html: copy-file out/tmp/about/index.min.html\n")

        sitemap_inputs = " ".join(
            [f"entries/{e}" for e in entry_files]
            + [f"mixes/{m}" for m in mix_files]
            + [f"newsletters/{l}" for l in letter_files]
        )
        build_ninja.write(f"build out/tmp/sitemap.xml: assemble-sitemap {sitemap_inputs} | bin/build/assemble-sitemap.sh bin/build/vars.sh parts/about.html always-rebuild\n")
        build_ninja.write("build out/site/sitemap.xml: copy-file out/tmp/sitemap.xml\n")


    process.wait()
finally:
    os.remove(fifo_name)

