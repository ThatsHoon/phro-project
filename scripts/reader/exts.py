"""Extension -> module name under reader.formats, and SHELL_OPENERS, the lower-case words a shell command holds when
it opens a document with code of its own. Data only: `read.py hook` executes this file to tell a
document from anything else before it imports the reader."""
FORMATS = {
    "hwpx": "hwpx", "hwp": "hwp", "hwt": "hwp", "hwtx": "hwp", "hml": "hml",
    "odt": "odf", "ods": "odf", "odp": "odf", "odg": "odf", "odc": "odf", "odf": "odf", "odm": "odf",
    "ott": "odf", "ots": "odf", "otp": "odf", "otg": "odf", "otc": "odf", "oth": "odf",
    "fodt": "odf", "fods": "odf", "fodp": "odf", "fodg": "odf",
    "sxw": "odf", "stw": "odf", "sxg": "odf", "sxc": "odf", "stc": "odf", "sxi": "odf", "sti": "odf",
    "sxd": "odf", "std": "odf", "sxm": "odf",
    "docm": "ooxml", "pptm": "ooxml", "ppsx": "ooxml",
    "docx": "ooxml", "dotx": "ooxml", "dotm": "ooxml",
    "pptx": "ooxml", "potx": "ooxml", "potm": "ooxml", "ppsm": "ooxml",
    "xlsx": "ooxml", "xlsm": "ooxml", "xltx": "ooxml", "xltm": "ooxml",
    "vsdx": "vsdx", "epub": "epub", "xps": "xps", "oxps": "xps",
    "doc": "doc", "dot": "doc", "xls": "xls", "xlt": "xls", "xla": "xls", "xlw": "xls", "cell": "xls",
    "ppt": "ppt", "pot": "ppt", "pps": "ppt", "show": "ppt",
    "xlsb": "xlsb",
    "eml": "mail", "mht": "mail", "mhtml": "mail", "msg": "msg", "oft": "msg", "mbox": "mbox", "mbx": "mbox",
    "fb2": "fb2", "fbz": "fb2", "vdx": "vdx", "vsx": "vdx", "vtx": "vdx", "chm": "chm", "one": "one",
    "pst": "pst", "ost": "pst",
    "rtf": "rtf", "wpd": "wpd", "wp": "wpd", "wp5": "wpd", "wp6": "wpd", "wp7": "wpd", "wpt": "wpd",
    "mobi": "mobi", "azw3": "mobi",
    "pages": "iwork", "numbers": "iwork", "key": "iwork",
    "djvu": "djvu", "djv": "djvu",
    "mdb": "jet", "accdb": "jet", "mde": "jet", "accde": "jet", "accdr": "jet",
    "pub": "pub", "vsd": "vsd", "vst": "vsd", "vsdm": "vsdx", "vstx": "vsdx", "mpp": "mpp", "mpt": "mpp",
    "pdf": "pdf",
    "wmf": "picture", "emf": "picture", "wmz": "picture", "emz": "picture", "tif": "picture", "tiff": "picture",
    "pct": "picture", "pict": "picture", "wpg": "picture",
}
SHELL_OPENERS = ("docx", "openpyxl", "pptx", "zipfile", "unzip", "7z", "pdftotext", "pypdf", "fitz", "pymupdf", "pdfplumber",
                 "pdfminer", "olefile", "pyhwp", "hwp5", "pandoc", "soffice", "markitdown", "pdfium", "expand-archive",
                 "win32com", "comobject", "read_excel")
