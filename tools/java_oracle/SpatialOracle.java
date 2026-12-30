import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import org.datakurator.ffdq.api.DQResponse;
import org.datakurator.ffdq.api.result.AmendmentValue;
import org.datakurator.ffdq.api.result.ComplianceValue;
import org.datakurator.ffdq.api.result.IssueValue;
import org.filteredpush.qc.georeference.DwCGeoRefDQ;
import org.filteredpush.qc.georeference.util.GEOUtil;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;
import org.json.simple.parser.JSONParser;

/**
 * Java oracle for the Step 16a spatial Tests: one JSON object per line ({"op": OP, "args": [...]})
 * on stdin, {"op", "args", "java": [state, value]} on stdout. Operations:
 * COUNTRYCODE (latitude, longitude, countryCode, bufferInMeters, sourceAuthority),
 * STATE (latitude, longitude, stateProvince, sourceAuthority, bufferInMeters),
 * CENTER (latitude, longitude, countryCode, uncertainty, bufferInMeters, sourceAuthority),
 * TM (latitude, longitude, scientificName, taxonIsMarine, geospatialLand, assumptionOnUnknownBiome,
 * bufferInMeters; asks the live WoRMS service, so it is not part of the stored parity data),
 * and, for Step 16b, FROMCOORDINATES (AMENDMENT_COUNTRYCODE_FROM_COORDINATES: latitude, longitude,
 * countryCode, sourceAuthority) and TRANSPOSED (AMENDMENT_COORDINATES_TRANSPOSED: latitude,
 * longitude, countryCode, sourceAuthority), which answer [state, {amended terms} or null], and the
 * helpers COUNTRYFORPOINT (latitude, longitude as text; GEOUtil.getCountryForPoint: the alpha-3 code,
 * XZ for the high seas, or null, also for text that is not a coordinate) and NEARCOUNTRY (country code, latitude,
 * longitude, distance in km; GEOUtil.isPointNearCountryPlusEEZ), and the helpers NEARLAND (longitude, latitude, invert, bufferInMeters; the spatial part of
 * VALIDATION_COORDINATESTERRESTRIALMARINE_CONSISTENT, which needs the WoRMS service for the
 * rest) and KNOWNPRIMARY (name; GEOUtil.isPrimaryAloneKnown). Helpers answer ["BOOLEAN", "true"].
 * Build and run: see tools/java_oracle/README.md.
 */
public class SpatialOracle {
    @SuppressWarnings("unchecked")
    private static void amendment(JSONArray java, DQResponse<AmendmentValue> r) {
        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
        if (r.getValue() == null) {
            java.add(null);
        } else {
            JSONObject object = new JSONObject();
            object.putAll(r.getValue().getObject());
            java.add(object);
        }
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
                switch (op) {
                    case "COUNTRYCODE": {
                        DQResponse<ComplianceValue> r =
                            DwCGeoRefDQ.validationCoordinatesCountrycodeConsistent(a[0], a[1], a[2], a[3], a[4]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    case "STATE": {
                        DQResponse<ComplianceValue> r =
                            DwCGeoRefDQ.validationCoordinatesStateprovinceConsistent(a[0], a[1], a[2], a[3], a[4]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    case "CENTER": {
                        DQResponse<IssueValue> r =
                            DwCGeoRefDQ.issueCoordinatesCenterofcountry(a[0], a[1], a[2], a[3], a[4], a[5]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    case "TM": {
                        DQResponse<ComplianceValue> r =
                            DwCGeoRefDQ.validationCoordinatesTerrestrialmarine(a[0], a[1], a[2], a[3], a[4], a[5], a[6]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    case "FROMCOORDINATES":
                        amendment(java, DwCGeoRefDQ.amendmentCountrycodeFromCoordinates(a[0], a[1], a[2], a[3]));
                        break;
                    case "TRANSPOSED":
                        amendment(java, DwCGeoRefDQ.amendmentCoordinatesTransposed(a[0], a[1], a[2], a[3]));
                        break;
                    case "COUNTRYFORPOINT":
                        java.add("STRING");
                        java.add(countryForPoint(a[0], a[1]));
                        break;
                    case "NEARCOUNTRY":
                        java.add("BOOLEAN");
                        java.add(String.valueOf(GEOUtil.isPointNearCountryPlusEEZ(a[0],
                            Double.parseDouble(a[1]), Double.parseDouble(a[2]), Double.parseDouble(a[3]))));
                        break;
                    case "NEARLAND":
                        java.add("BOOLEAN");
                        java.add(String.valueOf(GEOUtil.isOnOrNearLand(Double.parseDouble(a[0]),
                            Double.parseDouble(a[1]), Boolean.parseBoolean(a[2]), Double.parseDouble(a[3]))));
                        break;
                    case "KNOWNPRIMARY":
                        java.add("BOOLEAN");
                        java.add(String.valueOf(GEOUtil.isPrimaryAloneKnown(a[0])));
                        break;
                    default:
                        throw new IllegalArgumentException(op);
                }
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

    private static String countryForPoint(String latitude, String longitude) throws Exception {
        if (latitude == null || longitude == null) {
            return null;
        }
        double lat;
        double lon;
        try {
            lat = Double.parseDouble(latitude.trim());
            lon = Double.parseDouble(longitude.trim());
        } catch (NumberFormatException e) {
            return null;
        }
        if (!(Math.abs(lat) <= 90d && Math.abs(lon) <= 180d)) {
            return null;
        }
        GEOUtil.CountryForPoint found = GEOUtil.getCountryForPoint(lat, lon);
        return found.isHighSeas() ? "XZ" : found.getCountryCode3();
    }
}
