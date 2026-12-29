GGRAPH /GRAPHDATASET NAME="ds" VARIABLES=id group MISSING=LISTWISE
 /GRAPHSPEC SOURCE=INLINE.
BEGIN GPL
 SOURCE: s=userSource(id("ds"))
 DATA: id=col(source(s), name("id"))
 DATA: group=col(source(s), name("group"))
 ELEMENT: line(position(id*group))
END GPL.
