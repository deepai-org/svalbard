# K10 release-fill checks

Both raw K10 reports here refer to the actual filled GDS files. Wired used 67dd90ed and RF used 124fe0f8. Both scans count the fill flow's seven dummy layers. No dummy touched functional geometry or entered a pad or keepout. The 1,326 block-drawn wired dummies in keepouts are recorded separately and outside the fill-flow count.

Each negative control adds one functional-metal contact, one dummy in a pad and one in a keepout. The expected fault count is three per chip. The staging SHA lists require the original K10 directories as the working directory. The wired combined K8/K10 result was reproduced by the manifest-bound check_wells_fill.py under /tmp/v9b-release-integration, which checks absolute tool paths as well as content. The RF combined result requires the final release source.txt.
