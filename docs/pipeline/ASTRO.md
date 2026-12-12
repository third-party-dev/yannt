# Publish pipeline content in Starlight

From `docs/pipeline`, run:

```sh
./build.sh --targets astro
```

The export contains one self-contained manual folder at
`out/astro/src/content/docs/manual/`. Copy that whole folder into
`src/content/docs/` in your Starlight project. It contains the pages and an
`_pipeline/` directory with HTML fragments, the Astro component, and images.
Astro bundles the imported images when your site builds.

To publish under `src/content/docs/docs/name-of-manual/`, generate with:

```sh
./build.sh --targets astro --astro-prefix docs/name-of-manual
```

Copy `out/astro/src/content/docs/docs/name-of-manual/` into your site's
`src/content/docs/docs/`. Choose the final path when exporting so cross-page
URLs match that path. The prefix uses lowercase slugs. For a site configured
with `base: '/project'`, also pass `--astro-base /project`.
The export defaults to URLs without trailing slashes, matching
`trailingSlash: 'never'`. For a site using `trailingSlash: 'always'`, pass
`--astro-trailing-slash always`.

The generator preserves the pipeline's heading and source line IDs. For example,
with the default prefix a post can link to the first assignment of `best_guess`:

```markdown
[Where the CLI sets `best_guess`](/manual/listing-file-charset-normalizer-cli-main-py#listing--charset-normalizer-cli-main-py-L235)
```

To include the listing and comments on the same page, use an MDX post. For a post
in `src/content/docs/blog/`, the imports could look like this:

```mdx
---
title: How the CLI writes its output
---

import Comment from '../../../components/Comment.astro';
import PipelineContent from '../manual/_pipeline/PipelineContent.astro';
import listing from '../manual/_pipeline/listing-file-charset-normalizer-cli-main-py.html?raw';

<PipelineContent html={listing} />

<Comment />
```

Use the existing import path and props for your comment component. The generator
keeps the listing HTML in a fragment so Astro preserves code whitespace and
links. Starlight provides the page layout. The generated index links to the parts in manifest order.

Web and Astro publish each Python source file on its own page. The listing
index links to those pages and retains the source attribution. Local variable
links stay within their file, and references to definitions in other files
point to that file's page. PDF and EPUB keep the combined source listing.
The web sidebar groups source pages into collapsible folders. In Starlight,
the middleware below also builds a collapsible source directory tree in the
left sidebar, using the site's existing links and active-page state.

To enable Starlight's right-hand table of contents for the HTML fragments, add
the exported middleware to the Starlight options in `astro.config.mjs`:

```js
starlight({
  title: 'My site',
  routeMiddleware: './src/content/docs/manual/_pipeline/toc.ts',
})
```

For the nested example, use
`./src/content/docs/docs/name-of-manual/_pipeline/toc.ts`. If you already have
route middleware, add this path to its array. The middleware supplies the
pipeline's heading IDs and labels to the standard desktop and mobile tables of
contents. Heading depth follows the manifest's `toc_depth`. Each generated
page can also adjust its `tableOfContents` frontmatter.
