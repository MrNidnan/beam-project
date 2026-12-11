#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# HTML for the About dialog, shared by the wx and Qt UIs.

CUSTOMIZE_URL = "https://github.com/MrNidnan/beam-project/blob/master/wiki/User%20Manual%20-%20Customize%20the%20Display.md"
DISPLAY_TAGS_URL = "https://github.com/MrNidnan/beam-project/blob/master/wiki/Display%20Tags.md"


def build_about_html(get_string):
    """get_string: BeamSettings.getString."""
    s = get_string
    return """\
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: sans-serif; margin: 12px; font-size: 11pt;">

<h2 style="margin-bottom: 2px;">Beam &nbsp; <small style="color:#666;">v{version}</small></h2>
<p style="color:#444;">{copyright}</p>

<p>{description}</p>

<h3>Getting started</h3>
<p>Beam takes the ID3 tags from your music files &ndash; Artist, Title,
Album, and so on &ndash; and displays information about the previous,
current or next song. Tag values can optionally be modified or corrected
before they are shown.</p>
<p>With custom rules, Beam can filter and detect relevant information about
the current playlist or song and display it however you need. See the
documentation links below to set up players and rules.</p>
<p>Custom read tags can be placed in any layout field using a
<code>%TagName</code> placeholder &ndash; e.g. <code>%Artist</code>,
<code>%Title</code>, <code>%NextTitle</code> &ndash; and Beam substitutes
the live value at display time.</p>
<ul>
  <li><a href="{customize}">User Manual &ndash; Customize the Display</a></li>
  <li><a href="{displaytags}">Display Tags reference</a></li>
</ul>

<h3>Links</h3>
<ul>
  <li><a href="{github}">Documentation &amp; setup (GitHub)</a></li>
  <li><a href="{facebook}">Facebook</a></li>
  <li><a href="{website}">Old Project website</a></li>
  <li><a href="{bitbucket}">Legacy wiki on Bitbucket (reference)</a></li>
</ul>

<h3>Developers</h3>
<p>{developer}</p>
<p><a href="{authors}">Full authors list (AUTHORS.md)</a></p>

<h3>License</h3>
<p style="font-size:9pt; color:#555;">{license}</p>

<h3>Credits</h3>
<p>{artist}</p>

</body>
</html>""".format(
        version=s("version"),
        customize=CUSTOMIZE_URL,
        displaytags=DISPLAY_TAGS_URL,
        copyright=s("aboutcopyright"),
        description=s("aboutdialogdescription"),
        github=s("aboutgithub"),
        facebook=s("aboutfacebook"),
        website=s("aboutwebsite"),
        bitbucket=s("aboutbitbucket"),
        developer=s("aboutdeveloper").replace("\n", "<br>"),
        authors=s("aboutauthors"),
        license=s("aboutdialoglicense"),
        artist=s("aboutartist"),
    )
