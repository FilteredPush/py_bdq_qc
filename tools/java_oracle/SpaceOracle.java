import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import org.filteredpush.qc.georeference.DwCGeoRefDQ;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;
import org.json.simple.parser.JSONParser;
import org.datakurator.ffdq.api.DQResponse;
import org.datakurator.ffdq.api.result.ComplianceValue;

/**
 * Java oracle for the Step 13a SPACE Tests: reads one JSON object per line
 * ({"op": LABEL, "args": [...]}) from stdin and writes {"op", "args", "java": [state, value]}.
 * "op" is the Test label; "args" holds the ActedUpon and Consulted values in the Java signature
 * order, then the Parameters (a number as a string, or null for the default).
 * Build and run: see tools/java_oracle/README.md.
 */
public class SpaceOracle {
    private static Double d(Object o) {
        return o == null ? null : Double.valueOf((String) o);
    }

    @SuppressWarnings("unchecked")
    public static void main(String[] argv) throws Exception {
        PrintStream out = new PrintStream(System.out, false, "UTF-8");
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        JSONParser parser = new JSONParser();
        String line;
        while ((line = in.readLine()) != null) {
            if (line.isBlank()) continue;
            JSONObject row = (JSONObject) parser.parse(line);
            String op = (String) row.get("op");
            JSONArray args = (JSONArray) row.get("args");
            String[] a = new String[args.size()];
            for (int i = 0; i < a.length; i++) a[i] = (String) args.get(i);
            JSONArray java = new JSONArray();
            try {
                DQResponse<ComplianceValue> r;
                switch (op) {
                    case "VALIDATION_LOCATION_NOTEMPTY":
                        // Java order: higherGeography, higherGeographyID, continent, waterBody,
                        // islandGroup, island, country, countryCode, stateProvince, county,
                        // municipality, locality, locationID, verbatimLocality, verbatimCoordinates,
                        // verbatimLatitude, verbatimLongitude, decimalLatitude, decimalLongitude,
                        // footprintWKT
                        r = DwCGeoRefDQ.validationLocationNotempty(a[0], a[1], a[2], a[3], a[4], a[5],
                            a[6], a[7], a[8], a[9], a[10], a[11], a[12], a[13], a[14], a[15], a[16],
                            a[17], a[18], a[19]);
                        break;
                    case "VALIDATION_COUNTRY_NOTEMPTY":
                        r = DwCGeoRefDQ.validationCountryNotempty(a[0], a[1]);
                        break;
                    case "VALIDATION_COUNTRYCODE_NOTEMPTY":
                        r = DwCGeoRefDQ.validationCountrycodeNotempty(a[0]);
                        break;
                    case "VALIDATION_GEODETICDATUM_NOTEMPTY":
                        r = DwCGeoRefDQ.validationGeodeticdatumNotempty(a[0]);
                        break;
                    case "VALIDATION_DECIMALLATITUDE_NOTEMPTY":
                        r = DwCGeoRefDQ.validationDecimallatitudeNotempty(a[0]);
                        break;
                    case "VALIDATION_DECIMALLONGITUDE_NOTEMPTY":
                        r = DwCGeoRefDQ.validationDecimallongitudeNotempty(a[0]);
                        break;
                    case "VALIDATION_DECIMALLATITUDE_INRANGE":
                        r = DwCGeoRefDQ.validationDecimallatitudeInrange(a[0]);
                        break;
                    case "VALIDATION_DECIMALLONGITUDE_INRANGE":
                        r = DwCGeoRefDQ.validationDecimallongitudeInrange(a[0]);
                        break;
                    case "VALIDATION_COORDINATES_NOTZERO":
                        r = DwCGeoRefDQ.validationCoordinatesNotzero(a[0], a[1]);
                        break;
                    case "VALIDATION_COORDINATEUNCERTAINTY_INRANGE":
                        r = DwCGeoRefDQ.validationCoordinateuncertaintyInrange(a[0]);
                        break;
                    case "VALIDATION_MINDEPTH_INRANGE":
                        r = DwCGeoRefDQ.validationMindepthInrange(a[0], d(args.get(1)), d(args.get(2)));
                        break;
                    case "VALIDATION_MAXDEPTH_INRANGE":
                        r = DwCGeoRefDQ.validationMaxdepthInrange(a[0], d(args.get(1)), d(args.get(2)));
                        break;
                    case "VALIDATION_MINDEPTH_LESSTHAN_MAXDEPTH":
                        r = DwCGeoRefDQ.validationMindepthLessthanMaxdepth(a[0], a[1]);
                        break;
                    case "VALIDATION_MINELEVATION_INRANGE":
                        r = DwCGeoRefDQ.validationMinelevationInrange(a[0], d(args.get(1)), d(args.get(2)));
                        break;
                    case "VALIDATION_MAXELEVATION_INRANGE":
                        r = DwCGeoRefDQ.validationMaxelevationInrange(a[0], d(args.get(1)), d(args.get(2)));
                        break;
                    case "VALIDATION_MINELEVATION_LESSTHAN_MAXELEVATION":
                        r = DwCGeoRefDQ.validationMinelevationLessthanMaxelevation(a[0], a[1]);
                        break;
                    default:
                        throw new IllegalArgumentException(op);
                }
                java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                java.add(r.getValue() == null ? null : ((ComplianceValue) r.getValue()).getLabel());
            } catch (Throwable t) {
                java.clear();
                java.add("EXCEPTION");
                java.add(t.getClass().getSimpleName());
            }
            JSONObject res = new JSONObject();
            res.put("op", op);
            res.put("args", args);
            res.put("java", java);
            out.println(res.toJSONString());
        }
        out.flush();
    }
}
